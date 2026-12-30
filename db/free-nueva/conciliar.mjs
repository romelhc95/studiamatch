// Lectura separada del piloto. El corte de partida y los bytes de cada orden
// ya aprobada los conserva el custodio fuera de la base.
import { guard012,orderGuard } from './contrato.mjs';
import { createHash } from 'node:crypto';
export function pilotSQL(pin, decisions) {
  if (!/^[a-f0-9]{64}$/.test(pin) || typeof pin!=='string' ||
      !Array.isArray(decisions) || decisions.length>6) throw Error('Evidencia incompatible');
  const hashes=decisions.map(({raw,approval})=>{
    if(typeof raw!=='string'||createHash('sha256').update(raw).digest('hex')!==approval)
      throw Error('Orden sin cotejo');
    return "('"+Buffer.from(raw).toString('hex')+"','"+approval+"')";
  });
  const expected=hashes.length?'VALUES '+hashes.join(','):'SELECT NULL::text,NULL::text WHERE false';
  return `WITH expected(raw,pin) AS (${expected}),
    orders AS (SELECT convert_from(decode(raw,'hex'),'UTF8')::jsonb q,decode(pin,'hex') approval FROM expected),
    pairs AS (SELECT i.id,i.is_active enabled,p.is_active configured,i.website_url,
        to_jsonb(i)-'is_active' inst,to_jsonb(p)-'is_active' profile
      FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p ON i.id=p.institution_id),
    events AS (SELECT * FROM catalogo_privado.pair_event),
    accepted AS (SELECT e.* FROM events e JOIN pairs p ON e.institution_id=p.id
       JOIN orders o ON o.approval=e.approval_hash
      WHERE e.order_id::text=q->>'id' AND e.site_type=q->>'site_type' AND e.site_type=p.profile->>'site_type' AND e.institution_id::text=q->>'institution'
        AND q->>'target'=encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),
          current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex')
        AND encode(e.operator_hash,'hex')=q->>'operator' AND encode(e.approver_hash,'hex')=q->>'approver'
        AND q->>'action'=CASE WHEN e.active THEN 'enable' ELSE 'disable' END
        AND (q->>'extractor') IS NOT DISTINCT FROM encode(e.extractor,'hex')
        AND (q->>'auto_until')::bigint IS NOT DISTINCT FROM extract(epoch FROM e.auto_until)
        AND (q->>'extra_seed') IS NOT DISTINCT FROM e.extra_seed
        AND (q->>'previous') IS NOT DISTINCT FROM e.previous_id::text
        AND e.recorded_at>=to_timestamp((q->>'since')::bigint) AND e.recorded_at<to_timestamp((q->>'until')::bigint)
        AND e.origin=q->>'origin' AND (p.website_url=e.origin OR starts_with(p.website_url,e.origin||'/'))
        AND encode(e.pair_hash,'hex')=q->>'pair'
        AND e.pair_hash=sha256(convert_to(jsonb_build_array(p.inst,p.profile)::text,'UTF8'))
        AND (e.active OR EXISTS(SELECT FROM events prior WHERE prior.order_id=e.previous_id AND prior.active
          AND (prior.institution_id,prior.pair_hash,prior.origin)=(e.institution_id,e.pair_hash,e.origin)
          AND prior.recorded_at<=e.recorded_at))),
    summary AS (SELECT count(*) AS n,count(*) FILTER(WHERE enabled) AS active,
        bool_and(enabled=configured AND enabled=(EXISTS(SELECT FROM events e WHERE e.institution_id=p.id AND e.active)
          AND NOT EXISTS(SELECT FROM events e WHERE e.institution_id=p.id AND NOT e.active))) consistent,
        encode(sha256(convert_to(jsonb_build_object('institutions',jsonb_agg(inst ORDER BY id),
          'profiles',jsonb_agg(profile ORDER BY id))::text,'UTF8')),'hex') digest FROM pairs p)
  SELECT jsonb_build_object('pairs',n,'active',active,'events',(SELECT count(*) FROM events),
    'verified',coalesce((${guard012} OR ${orderGuard}) AND n=28 AND active<=3 AND consistent AND digest='${pin}'
      AND (SELECT count(*) FROM catalogo_privado.institutions)=28
      AND (SELECT count(*) FROM catalogo_privado.institution_profiles)=28
      AND (SELECT count(*) FROM events)=${decisions.length}
      AND (SELECT count(DISTINCT order_id) FROM accepted)=${decisions.length},false))
    FROM summary`;
}
