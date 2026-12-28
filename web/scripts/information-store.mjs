// Adaptador privado de 006. query confirma COMMIT antes de devolver rows, sin registrar parámetros.
// resolveApproval debe vincular el permiso web con la decisión de BD, jamás solo por course_id.
export function informationStore(query, quota, resolveApproval) {
  const run = (sql, data) => query(sql, [JSON.stringify(data)]);
  return {
    quota,
    async record({id, offer, email, consent}) {
      const binding = await resolveApproval(offer);
      if (!binding || binding.reference !== offer.reference) throw Error('Permiso');
      const rows = await run(`
        SELECT catalogo_privado.request_information((p->>'id')::uuid,d.request_id,d.edition_id,
          d.revision_no,d.digest,p->>'email',p->>'consent',
          least(to_timestamp((p->>'deadline')::double precision/1000),clock_timestamp()+interval '24 hours')) AS id
        FROM (SELECT $1::jsonb p) input JOIN catalogo_privado.decision d ON
          d.request_id=(p->>'approval')::uuid AND d.course_id=(p->>'course')::uuid
          AND d.edition_id=(p->>'edition')::bigint AND d.revision_no=(p->>'revision')::bigint
          AND d.digest=decode(p->>'digest','hex') AND d.round_id=(p->>'round')::uuid AND d.action='approve'
        WHERE isfinite(to_timestamp((p->>'deadline')::double precision/1000))`,
        { ...binding, id, email, consent, deadline:offer.deadline });
      if (rows.length !== 1) throw Error('Sin acuse');
      return rows[0].id;
    },
    async claim(key) {
      const rows = await run(`
        UPDATE admin_privado.notification_outbox o SET delivery='sending',attempt_id=(p->>'attempt')::uuid,
          attempt_until=least(r.send_by,r.received_at+interval '24 hours',clock_timestamp()+interval '20 seconds')
        FROM admin_privado.information_requests r,(SELECT $1::jsonb p) input
        WHERE o.request_id=r.request_id AND r.request_id=(p->>'id')::uuid AND o.audience=p->>'audience'
          AND o.delivery='queued' AND r.attention<>'closed'
          AND clock_timestamp()<least(r.send_by,r.received_at+interval '24 hours')
        RETURNING o.request_id AS id,o.audience,o.attempt_id AS attempt,
          floor(extract(epoch FROM r.received_at)*1000) AS received,
          floor(extract(epoch FROM o.attempt_until)*1000) AS until,
          CASE WHEN o.audience='requester' THEN r.contact_email END AS email`,key);
      return rows[0];
    },
    async finish(result) {
      const rows = await run(`
        UPDATE admin_privado.notification_outbox o SET delivery=p->>'delivery',ack_hash=decode(p->>'ack','hex')
        FROM (SELECT $1::jsonb p) input
        WHERE o.request_id=(p->>'id')::uuid AND o.audience=p->>'audience'
          AND o.attempt_id=(p->>'attempt')::uuid AND o.delivery='sending'
        RETURNING o.delivery`,result);
      if (rows.length !== 1 || rows[0].delivery !== result.delivery) throw Error('Acuse incierto');
    },
  };
}
