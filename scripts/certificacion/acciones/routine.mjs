import {infer} from '../station.mjs';
import {evidence,validate} from '../extraction.mjs';
import {flight} from './flight.mjs';
import {createHash} from 'node:crypto';
import {discover,courseReader} from '../course.mjs';
import {check,whole} from './contrato.mjs';

export const stations=['FG1','FG2','FG3'];
export function due(at,station,calendar){
  check(stations.includes(station));
  const values=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Lima',hourCycle:'h23',
    year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).formatToParts(at);
  const {year,month,day,hour,minute}=Object.fromEntries(values.map(x=>[x.type,Number(x.value)]));
  const dow=new Date(Date.UTC(year,month-1,day)).getUTCDay()||7;
  const row=calendar??{minute:station==='FG3'?360:0,days:[1,2,3,4,5,6,7],lastSunday:station==='FG1',paused:false};
  const date=[year,...[month,day].map(n=>String(n).padStart(2,'0'))].join('-');
  if(row.paused!==false||row.minute===null||row.last===date||!row.days.includes(dow)||
     (row.lastSunday&&(dow!==7||new Date(Date.UTC(year,month-1,day+7)).getUTCMonth()===month-1)))return null;
  const elapsed=hour*60+minute-row.minute;
  return elapsed>=0&&elapsed<60?date:null;
}

function originOf(value){
  const u=new URL(value);
  check(u.href===value&&u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&!u.search&&!u.hash&&
    /^[a-z0-9-]+(?:[.][a-z0-9-]+)*[.][a-z]{2,}$/.test(u.hostname));
  return u.origin;
}
function candidates(bytes){
  const list=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
  check(list['@type']==='ItemList'&&Array.isArray(list.itemListElement)&&list.itemListElement.length<=100);
  const unique=new Map();
  for(const entry of list.itemListElement){
    const x=entry.item??entry;
    if(!['CollegeOrUniversity','EducationalOrganization','Organization'].includes(x['@type']))continue;
    const origin=originOf(x.url);
    check(typeof x.name==='string'&&x.name.trim()&&x.name.length<=160&&!/[<>@\x00-\x1f]/.test(x.name));
    const slug=x.name.normalize('NFD').replace(/\p{Mark}/gu,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
    check(slug&&(!unique.has(origin)||unique.get(origin).name===x.name));
    unique.set(origin,{origin,name:x.name,slug});
  }
  return [...unique.values()];
}

// Contrato 019 v1. Separar el dominio interno al cambiar la equivalencia
// del documento. Cambiar el contrato si cambia la semántica de los campos.
async function documentProof(bytes,raw){
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  if(!text.startsWith('<'))return 'v1:'+raw;
  let buildStamp=false;
  const stable=text.replace(/\r\n?/g,'\n')
    .replace(/^<!doctype html>/i,'<!doctype html>')
    // Solo el prólogo exacto. No recorrer etiquetas del cuerpo ni tocar valores.
    .replace(/^(<!doctype html>[ \t\n]*<html)(?:[ \t\n]+lang[ \t\n]*=[ \t\n]*"([a-zA-Z-]+)")?[ \t\n]*>([ \t\n]*<head)[ \t\n]*>/,
      (_,root,lang,head)=>root+(lang?' lang="'+lang+'"':'')+'>'+head+'>')
    .replace(/^(<!doctype html>\s*<html(?: lang="[a-zA-Z-]+")?>\s*<head>\s*<meta name="build-timestamp" content=")(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)">/,
      (all,prefix,stamp)=>{
        if(!Number.isFinite(Date.parse(stamp)) || new Date(stamp).toISOString()!==stamp.replace('Z','.000Z'))return all;
        buildStamp=true;
        return prefix+'UTC">';
      })
    .replace(/<\/html>[ \t\n]*$/i,'</html>');
  const stream=await flight(stable);
  if(stream)return 'v1:'+createHash('sha256').update(buildStamp?'flight2:stamp:':'flight2:html:').update(stream).digest('hex');
  return 'v1:'+createHash('sha256').update(buildStamp?'stamp:':'html:').update(stable).digest('hex');
}

// Solo literales de una ficha. La agenda no es un resumen ni acredita duración.
async function complete(task,data,stage,input,output,enrich,began){
  const {signals}=input;
  if(!['duration','mode'].some(k=>output[k]===null)||
     [signals?.duration,signals?.mode].includes('conflict'))return;
  const summary=signals?signals.summary:task.rule.reader?null:input.description_long;
  const text=[input.name,summary].filter(Boolean).join(' · ');
  let request;
  try{request=evidence({...output,description_long:text});}catch{return;}
  if(!request)return;
  if(stage==='FG3'){
    const prior=task.replay;
    if(!prior||!data.document||prior.document!==data.document)return;
    const verified=validate(request,{duration:prior.duration,mode:prior.mode});
    for(const k of request.missing)if(verified[k]!==null)output[k]=verified[k];
  }else if(task.engine&&task.enginePin){
    data.enginePin=task.enginePin;
    if(!enrich||Date.now()-began>5000){
      data.inference={used:false,reason:'unavailable'};
      return;
    }
    try{data.inference=await infer(task.engine,request,enrich,output,true);}
    catch{data.inference={used:false,reason:'unconfirmed'};}
  }
}

// Solo se lee la dirección concedida por PG. Una URL descubierta no otorga
// autoridad de salida. El despliegue debe limitar la salida a destinos públicos.
export async function perform({step,monitor019=true,enrich},station,run,read){
  check(stations.includes(station)&&whole(run));
  const began=Date.now();
  const task=await step('take',{station,run});
  if(task===null)return {state:'idle',wait:0};
  if(task?.joined===true&&Object.keys(task).length===1)return {state:'joined',wait:0};
  const {job,url,origin,profile,rule,spacing}=task;
  check(originOf(url)===origin&&Number.isInteger(spacing)&&spacing>=2&&spacing<=86400);
  const res=await read(url,{method:'GET',credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});
  check(res.url===url&&!res.redirected&&!res.headers.has('location'));
  const data={status:res.status};
  if(res.status===200){
    const chunks=[];let size=0;
    for await(const part of res.body){size+=part.length;check(size<=2097152);chunks.push(part);}
    const bytes=Buffer.concat(chunks);
    data.hash=createHash('sha256').update(bytes).digest('hex');
    try{
      if(station==='FG1')data.institutions=candidates(bytes);
      else if(!rule){
        check(station==='FG2');
        data.links=await discover(bytes,{origin,profile},url);
      }else{
        check(rule.url===url);
        const reader=courseReader(rule);
        const normalized=await reader.normalized(bytes,profile,url);
        if(monitor019)data.document=await documentProof(bytes,data.hash);
        const output=reader.enriched(normalized);
        if(monitor019)await complete(task,data,station,normalized,output,enrich,began);
        data.fields=reader.classified(output);
      }
    }catch{data.issue='evidence';}
  }else await res.body?.cancel();
  const receipt=await step('finish',{station,run,job,data});
  check(receipt?.job===job&&['recorded','hold','qualified','review','retired','current','date_changed'].includes(receipt.state));
  return {state:receipt.state,wait:spacing,...receipt.closed===true?{closed:true}:{}};
}
