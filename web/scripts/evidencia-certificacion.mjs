// Solo servidor. El futuro lector privado debe ejecutar esta consulta parametrizada en el
// destino acreditado. Sin conexión, permisos, datos de sesión ni transporte por defecto.
export const evidenceSQL = `
SELECT jsonb_build_object(
  'id',d.course_id,'edition',d.edition_id::text,'revision',d.revision_no,
  'url',o.url,'start',e.starts,'zone',e.zone,
  'initial',jsonb_build_object('round',o.round_id,'capture',f.capture_id,'rawHash',encode(f.raw_hash,'hex'),
      'http',o.status,'at',extract(epoch FROM o.observed_at)*1000000,'until',extract(epoch FROM o.valid_until)*1000000),
  'decision',jsonb_build_object('approval',d.request_id,'round',d.round_id,'digest',encode(d.digest,'hex'),
      'publication','approved','at',extract(epoch FROM d.decided_at)*1000000,'until',extract(epoch FROM d.valid_until)*1000000)
) AS binding,
jsonb_build_array(
  (v.snapshot - ARRAY['institution_name','institution_slug','category_name']) ||
    jsonb_build_object('roi_months',NULL,'view_count',NULL,'comparison_count',NULL),
  jsonb_build_object('id',v.snapshot->'institution_id','name',v.snapshot->'institution_name','slug',v.snapshot->'institution_slug'),
  jsonb_build_object('id',v.snapshot->'category_id','name',v.snapshot->'category_name')
) AS projection,
CASE WHEN m.round_id IS NOT NULL THEN jsonb_build_object(
  'round',m.round_id,'edition',m.edition_id::text,'revision',m.revision_no,'course',m.course_id,
  'url',m.url,'start',m.observed_date,'digest',encode(m.observed_digest,'hex'),
  'http',m.status,'matched',m.matched,'at',extract(epoch FROM m.observed_at)*1000000,
  'until',extract(epoch FROM m.valid_until)*1000000) END AS monitor
FROM catalogo_privado.decision d
JOIN catalogo_privado.edition e USING(course_id,edition_id)
JOIN catalogo_privado.observation o USING(course_id,edition_id,revision_no,digest,round_id)
JOIN catalogo_privado.revision v USING(course_id,edition_id,revision_no,digest)
JOIN catalogo_privado.intake f ON f.capture_id=v.capture_id AND f.source_id=o.source_id AND f.url=o.url
JOIN catalogo_privado.flow_batch b ON b.batch=o.batch AND b.station='FG2'
LEFT JOIN LATERAL (
  SELECT x.* FROM catalogo_privado.observation x
  WHERE x.source_id=o.source_id AND x.url=o.url AND x.purpose='monitor' AND x.observed_at>=o.observed_at
  ORDER BY x.observed_at DESC LIMIT 1
) m ON true
WHERE d.request_id=ANY($1::uuid[]) AND d.action='approve'
  AND d.request_id=catalogo_privado.agreed(d.edition_id) AND catalogo_privado.evidence_current(d.edition_id)
  AND o.purpose='initial' AND o.status=200 AND o.matched AND NOT o.mass_failure AND NOT o.source_down
  AND o.observed_digest=f.raw_hash AND o.observed_date=e.starts AND o.observed_at=f.captured_at
  AND o.observed_at<=v.recorded_at AND v.recorded_at<=d.decided_at
  AND (m.round_id IS NULL OR EXISTS (
    SELECT FROM catalogo_privado.flow_batch x WHERE x.batch=m.batch AND x.station='FG3'
      AND x.phase IN ('running','done') AND m.observed_at>d.decided_at
      AND m.digest=d.digest AND NOT m.mass_failure AND NOT m.source_down))
ORDER BY d.request_id`;

const uuid = value => typeof value === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(value);
const digest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const live = (proof, now) => Number.isSafeInteger(proof?.at) && Number.isSafeInteger(proof.until)
  && proof.at > 0 && proof.at <= now * 1000 && now < Math.floor(proof.until / 1000);

// Microsegundos UTC en las pruebas de PG. Redondear los límites hacia abajo al servir en ms.
export function validApproval(grant, now) {
  const { initial, decision } = grant;
  return !Object.hasOwn(grant,'fg3') && !Object.hasOwn(grant,'monitor') &&
    uuid(grant.id) && typeof grant.edition === 'string' && /^[1-9]\d{0,18}$/.test(grant.edition) &&
    uuid(initial?.capture) && uuid(initial.round) && initial.http === 200 && digest(initial.rawHash) &&
    uuid(decision?.approval) && decision.publication === 'approved' && digest(decision.digest) &&
    decision.round === initial.round && live(initial,now) && live(decision,now) &&
    initial.at <= decision.at && decision.until <= initial.until;
}

export async function readApprovals(grants, query, fingerprint, now) {
  if (!grants.length) return new Map();
  try {
    const ids = grants.map(g => g.decision.approval);
    const rows = await query(evidenceSQL,[ids]);
    if (!Array.isArray(rows) || rows.length !== ids.length) throw Error();
    const byId = new Map(rows.map(row => [row.binding.decision.approval,row]));
    if (byId.size !== ids.length) throw Error();
    return new Map(grants.map(grant => {
      const { id, edition, revision, url, start, zone, initial, decision } = grant;
      const { binding, projection, monitor } = byId.get(decision.approval);
      if (fingerprint(binding) !== fingerprint({id,edition,revision,url,start,zone,initial,decision}) ||
          !Array.isArray(projection) || fingerprint(projection) !== grant.sha256) throw Error();
      // Solo NULL explícito prueba ausencia de vigilancia. Una lectura incompleta nunca equivale a NULL.
      if (monitor !== null && !(uuid(monitor.round) && monitor.round !== initial.round &&
          monitor.course === id && monitor.edition === edition && monitor.revision === revision &&
          monitor.url === url && monitor.start === start && monitor.digest === decision.digest &&
          monitor.http === 200 && monitor.matched === true && live(monitor,now) && monitor.at > decision.at)) throw Error();
      const until = Math.floor(Math.min(initial.until, decision.until, monitor?.until ?? Infinity) / 1000);
      return [id, { until, stamp:fingerprint([grant,monitor]) }];
    }));
  } catch {
    throw new Error('Evidencia privada de publicación ausente o discordante');
  }
}
