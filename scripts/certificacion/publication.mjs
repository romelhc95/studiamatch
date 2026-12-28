// Solo servidor. El permiso del proceso editorial externo se fija
// por una huella independiente. El corte es evidencia, nunca autorización.
import {createHash} from 'node:crypto';
import {readApprovals,validApproval} from '../../web/scripts/evidencia-certificacion.mjs';
import {validStart} from '../../web/scripts/pages-detalle.mjs';
import {sitePort} from './ports.mjs';

const sha=value=>createHash('sha256').update(value).digest('hex');
export const fingerprint=value=>sha(JSON.stringify(value,(_,item)=>item && typeof item==='object' && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b,'en'))) : item));

function requireLive(ok) {
  if(!ok) throw Error('Corte no disponible');
}

export function publication(connection,limit,text,pin){
  const site=sitePort(connection,limit);
  requireLive(typeof text==='string' && sha(text)===pin);
  const permit=JSON.parse(text);
  const grants=new Map(permit.approved.map(g=>[fingerprint(g),g]));
  requireLive(permit.origin==='https://'+connection.project+'.supabase.co' && grants.size===permit.approved.length
    && Number.isSafeInteger(permit.version) && permit.version>0 && grants.size>0 && grants.size<=1000);
  const references=[...grants.keys()];
  async function current(refs){
    requireLive(refs.length===references.length && references.every((r,i)=>r===refs[i]));
    const rows=[];
    for(const g of grants.values()) rows.push(await site.current(g.decision.approval));
    const now=Date.now();
    requireLive(Date.parse(permit.since)<=now && now<Date.parse(permit.until) &&
      permit.approved.every(g=>g.is_mock_data===false && validStart(g.start,g.zone,now) && validApproval(g,now)));
    const evidence=await readApprovals(permit.approved,async()=>rows,fingerprint,now);
    requireLive(evidence.size===grants.size);
    return {rows,evidence};
  }
  return {
    // Reservado al constructor. No exponer esta función por RPC de Pages.
    async buildCut(){
      const {rows}=await current(references);
      const content=JSON.stringify(rows);
      return {content,sha256:sha(content)};
    },
    service:{
      async available(refs,expected){
        if(pin!==expected) return false;
        try{await current(refs);return true;}catch{return false;}
      },
      quota:site.quota,claim:site.claim,finish:site.finish,
      async record({offer,id,email,consent}){
        const g=grants.get(offer.reference);
        requireLive(g && Number.isSafeInteger(offer.deadline));
        const {evidence}=await current(references);
        const deadline=Math.min(offer.deadline,evidence.get(g.id).until,Date.parse(permit.until));
        requireLive(Date.now()<deadline);
        return site.record({offer:{deadline,binding:{approval:g.decision.approval,round:g.initial.round,
          course:g.id,edition:g.edition,revision:g.revision,digest:g.decision.digest}},id,email,consent});
      },
    },
  };
}
