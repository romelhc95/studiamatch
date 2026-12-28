// Contrato alternativo explícito para certificación. El permiso independiente
// fija institución, origen y par inmutable. Una lista vacía no es ese permiso.
import {createHash} from 'node:crypto';
import {fingerprint} from './publication.mjs';
import {sitePort} from './ports.mjs';
import {readApprovals,validApproval} from '../../web/scripts/evidencia-certificacion.mjs';
import {validStart} from '../../web/scripts/pages-detalle.mjs';
import {displayCourse} from '../../web/src/lib/catalog-h2.cjs';
const hash=text=>createHash('sha256').update(text).digest('hex');
const keys='id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,description_long,syllabus,target_audience,requirements,certification,benefits,objectives,start_date,start_date_text,course_type,brochure_url,expected_monthly_salary,seniority_level,roi_months,view_count,comparison_count,created_at,updated_at'.split(',');
const check=ok=>{if(!ok)throw Error('Conjunto editorial no acreditado');};
export function editions(connection,limit,raw,pin){
  const site=sitePort(connection,limit);
  check(typeof raw==='string' && hash(raw)===pin);
  const policy=JSON.parse(raw);
  const {institution,pair,origin,since,until}=policy;
  check(JSON.stringify(policy)===raw && Object.keys(policy).sort().join(',')==='institution,mode,origin,pair,project,since,until'
    && policy.project===connection.project && policy.mode==='approved-editions-v1'
    && typeof institution==='string' && /^[0-9a-f-]{36}$/.test(institution) && /^[a-f0-9]{64}$/.test(pair)
    && new URL(origin).origin===origin && origin.startsWith('https://') && Number.isSafeInteger(since) && Number.isSafeInteger(until));
  async function current(expected){
    check(expected===pin && since<=Date.now() && Date.now()<until);
    const cut=await site.cut(institution,pair);
    const time=Date.now();
    check(cut.origin===origin && /^[1-9]\d*$/.test(cut.generation) && Array.isArray(cut.rows) && cut.rows.length<=1000);
    const offers=new Map(),rows=[];
    let deadline=until;
    for(const row of cut.rows){
      const {binding:b,projection}=row;
      const [c,i,k]=projection;
      check(Object.keys(c).length===keys.length && keys.every(key=>Object.hasOwn(c,key)) && c.id===b.id &&
        c.institution_id===institution && i.id===institution && c.category_id===k.id && c.url===b.url &&
        new URL(c.url).origin===origin && c.start_date===b.start && validStart(b.start,b.zone,time) &&
        Number.isSafeInteger(b.revision) && b.revision>0 && validApproval(b,time));
      const g={...b,sha256:fingerprint(projection)};
      const checked=await readApprovals([g],async()=>[row],fingerprint,time);
      const end=Math.min(until,checked.get(c.id).until);
      const proof=fingerprint(g);
      const day=new Intl.DateTimeFormat('sv-SE',{timeZone:b.zone}).format(time);
      check(!offers.has(proof) && time<end);
      offers.set(proof,{binding:{approval:b.decision.approval,round:b.initial.round,course:b.id,
        edition:b.edition,revision:b.revision,digest:b.decision.digest},deadline:end});
      deadline=Math.min(deadline,end);
      rows.push(JSON.stringify({course:displayCourse(c),edition:b.edition,revision:String(b.revision),proof,
        institution:[i.id,i.name,i.slug,null,null,null],category:[k.id,k.name],open:null,openUntil:null,
        sponsor:null,sponsorUntil:null,priority:0,today:day,until:end}));
    }
    check(since<=time && Date.now()<deadline);
    return {generation:cut.generation,time,until:deadline,rows,offers};
  }
  return {
    async page(offset,expected){
      const {generation,time,until,rows}=await current(expected);
      const total=rows.length;
      check(Number.isSafeInteger(offset) && offset>=0 && offset<=total);
      const digest=hash([generation,until,total,rows.join('\n')].join('\n'));
      return {generation,time,until,total,digest,offset,rows:rows.slice(offset,offset+100)};
    },
    quota:site.quota,claim:site.claim,finish:site.finish,
    async record({offer,id,email,consent}){
      const live=(await current(offer.scope)).offers.get(offer.reference);
      check(live && Date.now()<offer.deadline);
      return site.record({offer:{...live,deadline:Math.min(live.deadline,offer.deadline)},id,email,consent});
    }
  };
}
