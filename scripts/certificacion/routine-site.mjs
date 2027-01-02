// Lectura exclusivamente de la política de publicación del servicio. Sin contacto.
import {createHash} from 'node:crypto';
import {sitePort} from './ports.mjs';
import {displayCourse} from '../../web/src/lib/catalog-h2.cjs';
import {validStart} from '../../web/scripts/pages-detalle.mjs';
const hash=x=>createHash('sha256').update(x).digest('hex');
const check=x=>{if(!x)throw Error('Sin permiso de lectura');};
const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(x);
export async function servicePage(connection,raw,pin,offset){
  check(typeof raw==='string'&&hash(raw)===pin);
  const {mode,project,origins}=JSON.parse(raw);
  const permanent=mode==='service-021';
  check((permanent||mode==='service-016')&&project===connection.project&&Array.isArray(origins)&&origins.length>=1&&origins.length<=28);
  const rows=[],seen=new Set(),ids=new Set();
  let generation,until=Infinity;
  for(const grant of origins){
    const {institution,pair,origin}=grant;
    check(uuid(institution)&&!seen.has(institution)&&/^[a-f0-9]{64}$/.test(pair)&&
      origin.startsWith('https://')&&new URL(origin).origin===origin&&
      (permanent?Object.keys(grant).sort().join(',')==='institution,origin,pair':
      Number.isSafeInteger(grant.since)&&Number.isSafeInteger(grant.until)&&grant.since<=Date.now()&&Date.now()<grant.until));
    seen.add(institution);
    if(!permanent)until=Math.min(until,grant.until);
    const cut=await sitePort(connection).cut(institution,hash(mode+'/'+pair));
    generation??=cut.generation;
    check(cut.service===mode.slice(8)&&cut.origin===origin&&generation===cut.generation&&/^[1-9]\d*$/.test(generation)&&
      Array.isArray(cut.rows)&&cut.rows.length<=100);
    for(const row of cut.rows){
      const [c,i,k]=row.projection;
      check(uuid(row.job)&&(permanent?row.monitor===null:uuid(row.monitor))&&uuid(row.approval)&&new Set([row.job,row.monitor,row.approval]).size===3&&
        Number.isSafeInteger(row.captured)&&Number.isSafeInteger(row.until)&&
        (permanent?row.observed===null&&row.captured<=Date.now()*1000&&row.until===Date.parse(c.start_date+'T00:00:00-05:00')+86400000:
        Number.isSafeInteger(row.observed)&&row.captured<row.observed&&
        row.observed<=Date.now()*1000&&row.until<=row.observed/1000+86400000)&&
        /^[a-f0-9]{64}$/.test(row.raw)&&/^[1-9]\d{0,18}$/.test(row.edition)&&
        uuid(c.id)&&!ids.has(c.id)&&uuid(k.id)&&Object.keys(c).length===28&&c.institution_id===institution&&i.id===institution&&
        k.id===c.category_id&&new URL(c.url).origin===origin&&validStart(c.start_date,'America/Lima',Date.now())&&
        [i.name,k.name,c.name,c.mode,c.duration,c.slug].every(x=>typeof x==='string'&&x.trim()));
      ids.add(c.id);
      until=Math.min(until,row.until);
      rows.push(JSON.stringify({course:displayCourse(c),edition:row.edition,revision:String(row.captured),proof:null,
        institution:[i.id,i.name,i.slug,null,null,null],category:[k.id,k.name],open:null,openUntil:null,
        sponsor:null,sponsorUntil:null,priority:0,today:new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Lima'}).format(),until:permanent?row.until:Math.min(row.until,grant.until)}));
    }
  }
  const time=Date.now(),total=rows.length;
  // La última página de control debe repetir el mismo corte aun sin filas.
  if(permanent&&!total)until=Math.floor((time-18000000)/86400000)*86400000+104400000;
  check(time<until&&Number.isSafeInteger(offset)&&offset>=0&&offset<=total);
  return {generation,time,until,total,digest:hash([generation,until,total,rows.join('\n')].join('\n')),offset,rows:rows.slice(offset,offset+100)};
}
