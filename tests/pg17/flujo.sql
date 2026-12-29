-- Solo el clúster efímero del banco. Fechas de eventos desplazadas, sin ajustar el reloj del servidor.
BEGIN;
DO $$
BEGIN
  IF current_database()<>'replay_lab' OR current_setting('listen_addresses')<>'' OR
     current_setting('cluster_name') !~ '^sm_lab_[a-f0-9-]{36}$' OR inet_server_addr() IS NOT NULL
  THEN RAISE EXCEPTION 'Se requiere el banco aislado'; END IF;
END $$;
GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
SET LOCAL ROLE sm_admin_reader;
GRANT USAGE ON SCHEMA admin_privado TO sm_catalog_owner;
GRANT SELECT,INSERT,UPDATE ON admin_privado.information_requests,admin_privado.notification_outbox TO sm_catalog_owner;
CREATE POLICY banco ON admin_privado.information_requests TO sm_catalog_owner USING(true) WITH CHECK(true);
CREATE POLICY banco ON admin_privado.notification_outbox TO sm_catalog_owner USING(true) WITH CHECK(true);
SET LOCAL ROLE sm_catalog_owner;
SET LOCAL search_path=catalogo_privado,pg_catalog;
-- Políticas efímeras bajo RLS forzada y sin facultades para API.
DO $$
DECLARE obj text;
BEGIN
  FOR obj IN SELECT relname FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace AND relkind='r' LOOP
    EXECUTE format('CREATE POLICY banco ON %I TO sm_catalog_owner USING(true) WITH CHECK(true)',obj);
  END LOOP;
END $$;
CREATE FUNCTION pg_temp.probar(ok boolean, msg text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN IF ok IS NOT TRUE THEN RAISE EXCEPTION 'Incumplido: %',msg; END IF; END $$;
-- Las dos prohibiciones de 005 se comprueban ANTES de la simulación positiva.
DO $$
DECLARE inst uuid:=md5('laboratorio1')::uuid;
BEGIN
  BEGIN
    UPDATE institutions SET is_active=true WHERE id=inst;
    RAISE EXCEPTION 'Activación directa de institución';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    UPDATE institution_profiles SET is_active=true WHERE institution_id=inst;
    RAISE EXCEPTION 'Activación directa de perfil';
  EXCEPTION WHEN check_violation THEN NULL; END;
  PERFORM pg_temp.probar((SELECT count(*)=28 AND NOT bool_or(i.is_active OR p.is_active)
    FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id),'28 pares cerrados');
END $$;
CREATE TEMP TABLE origen AS SELECT statement_timestamp()-interval '4 days' AS t;
DO $$
DECLARE
  t timestamptz:=(SELECT origen.t FROM origen);
  inst uuid:=(SELECT id FROM institutions WHERE slug='ejemplo-1');
  cat uuid:=gen_random_uuid(); src uuid:=gen_random_uuid(); b uuid:=gen_random_uuid();
  item_id uuid:=gen_random_uuid(); cap uuid; cid uuid; rid uuid;
  actor_id bytea:=sha256('operador'::bytea); editor bytea:=sha256('editor'::bytea);
  address text; step text; h bytea; raw bytea; eid int; bad text;
  candidate uuid:=gen_random_uuid();
BEGIN
  INSERT INTO fg1_institution_candidate VALUES(gen_random_uuid(),candidate,1,NULL,
    'https://nueva.invalid','Inédita','inedita',actor_id,'propose',actor_id);
  INSERT INTO fg1_institution_candidate VALUES(gen_random_uuid(),candidate,2,1,
    'https://nueva.invalid','Inédita','inedita',actor_id,'accept',editor);
  BEGIN
    INSERT INTO fg1_institution_candidate VALUES(gen_random_uuid(),candidate,1,NULL,
      'https://nueva.invalid','Inédita','inedita',actor_id,'propose',actor_id);
    RAISE EXCEPTION 'Propuesta duplicada';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  PERFORM pg_temp.probar((SELECT count(*)=28 AND NOT bool_or(is_active) FROM institutions)
    AND NOT EXISTS(SELECT FROM institutions WHERE id=candidate),'FG1 no activa ni da de alta');
  INSERT INTO flow_control(station,max_attempts,budget) VALUES ('FG1',3,20),('FG2',3,20),('FG3',3,20);
  BEGIN
    INSERT INTO flow_batch VALUES(b,'FG1',inst,NULL,actor_id,actor_id,'running',t,statement_timestamp()+interval '5 minutes');
    RAISE EXCEPTION 'Estación en pausa';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Estación inactiva' THEN RAISE; END IF; END;
  UPDATE flow_control SET paused=false,circuit_open=false;
  BEGIN
    INSERT INTO flow_batch VALUES(b,'FG1',inst,NULL,actor_id,actor_id,'running',t,statement_timestamp()+interval '5 minutes');
    RAISE EXCEPTION 'Perfil inactivo';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Estación inactiva' THEN RAISE; END IF; END;
  -- Excepción temporal de 005 limitada al único par sintético. Ningún trigger de 006 se altera.
  ALTER TABLE institutions DROP CONSTRAINT institutions_is_active_check,
    ADD CHECK(NOT is_active OR (id=md5('laboratorio1')::uuid AND slug='ejemplo-1'));
  ALTER TABLE institution_profiles DROP CONSTRAINT institution_profiles_is_active_check,
    ADD CHECK(NOT is_active OR (institution_id=md5('laboratorio1')::uuid AND site_type='traditional_ssr'));
  UPDATE institutions SET is_active=true WHERE id=inst;
  UPDATE institution_profiles SET is_active=true WHERE institution_id=inst;
  INSERT INTO flow_batch VALUES(b,'FG1',inst,NULL,actor_id,actor_id,'running',t-interval '1 hour',statement_timestamp()+interval '5 minutes');
  INSERT INTO flow_attempt VALUES (b,item_id,1,t-interval '55 minutes',200);
  INSERT INTO flow_receipt(batch,item,attempt,station,institution_id,outcome,recorded_at)
    VALUES(b,item_id,1,'FG1',inst,'recorded',t-interval '54 minutes');
  INSERT INTO source_proposal SELECT src,inst,b,item_id,'https://ejemplo.invalid',sha256(convert_to(to_jsonb(ip)::text,'UTF8')),
    t-interval '53 minutes' FROM institution_profiles ip WHERE institution_id=inst;
  UPDATE flow_batch SET phase='done' WHERE batch=b;
  BEGIN
    INSERT INTO flow_attempt VALUES(b,gen_random_uuid(),1,t,200);
    RAISE EXCEPTION 'Intento en done';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Lote cerrado' THEN RAISE; END IF; END;
  PERFORM pg_temp.probar((SELECT count(*)=1 FROM flow_receipt WHERE batch=b AND item=item_id),'conciliar recibo');
  BEGIN
    INSERT INTO flow_batch VALUES(gen_random_uuid(),'FG2',inst,src,editor,actor_id,'running',t,statement_timestamp()+interval '5 minutes');
    RAISE EXCEPTION 'Sin aprobación';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Origen sin autorización' THEN RAISE; END IF; END;
  FOREACH bad IN ARRAY ARRAY['mismo actor','cambio de origen','caducada'] LOOP
    BEGIN
      UPDATE source_proposal SET approval_id=gen_random_uuid(),approved_by=CASE WHEN bad='mismo actor' THEN actor_id ELSE editor END,
        approved_at=t-interval '52 minutes',valid_until=CASE WHEN bad='caducada' THEN t ELSE t+interval '21 days' END,
        origin=CASE WHEN bad='cambio de origen' THEN 'https://otra.invalid' ELSE origin END WHERE source_id=src;
      RAISE EXCEPTION 'Aprobación defectuosa';
    EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Aprobación de origen incompatible' THEN RAISE; END IF; END;
  END LOOP;
  b:=gen_random_uuid();
  -- Caduca el permiso durante un lote vivo. El subbloque fallido no conserva la aprobación.
  BEGIN
    UPDATE source_proposal SET approval_id=gen_random_uuid(),approved_by=editor,approved_at=t-interval '52 minutes',
      valid_until=clock_timestamp()+interval '200 milliseconds' WHERE source_id=src;
    INSERT INTO flow_batch VALUES(b,'FG2',inst,src,actor_id,actor_id,'running',t,statement_timestamp()+interval '5 minutes');
    bad:='intento';
    PERFORM pg_sleep(0.22);
    INSERT INTO flow_attempt VALUES(b,item_id,1,t,200);
    RAISE EXCEPTION 'Permiso vencido';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Origen sin autorización' OR bad IS DISTINCT FROM 'intento'
    THEN RAISE; END IF; END;
  UPDATE source_proposal SET approval_id=gen_random_uuid(),approved_by=editor,approved_at=t-interval '52 minutes',
     valid_until=t+interval '21 days' WHERE source_id=src;
  BEGIN
    UPDATE source_proposal SET approval_id=gen_random_uuid() WHERE source_id=src;
    RAISE EXCEPTION 'Aprobación repetida';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Aprobación de origen incompatible' THEN RAISE; END IF; END;
  INSERT INTO categories VALUES(cat,'Laboratorio');
  INSERT INTO flow_batch VALUES(b,'FG2',inst,src,actor_id,actor_id,'running',t-interval '50 minutes',statement_timestamp()+interval '5 minutes');
  BEGIN
    bad:='renovar';
    UPDATE flow_batch SET lease_until=clock_timestamp()+interval '200 milliseconds' WHERE batch=b;
    bad:='vencido';
    PERFORM pg_sleep(0.22);
    INSERT INTO flow_attempt VALUES(b,item_id,1,t,200);
    RAISE EXCEPTION 'Plazo ignorado';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Lote fuera de plazo' OR bad<>'vencido' THEN RAISE; END IF; END;
  FOREACH bad IN ARRAY ARRAY['pausa','circuito','perfil','institución','lote'] LOOP
    BEGIN
      UPDATE flow_control SET paused=(bad='pausa'),circuit_open=(bad='circuito') WHERE station='FG2';
      IF bad='perfil' THEN UPDATE institution_profiles SET is_active=false WHERE institution_id=inst; END IF;
      IF bad='institución' THEN UPDATE institutions SET is_active=false WHERE id=inst; END IF;
      IF bad='lote' THEN UPDATE flow_batch SET phase='paused' WHERE batch=b; END IF;
      INSERT INTO flow_attempt VALUES(b,item_id,1,t,200);
      RAISE EXCEPTION 'Intento sin permiso';
    EXCEPTION WHEN raise_exception THEN IF SQLERRM NOT IN ('Estación inactiva','Lote cerrado') THEN RAISE; END IF; END;
  END LOOP;
  FOR j IN 1..2 LOOP
    cid:=gen_random_uuid(); cap:=gen_random_uuid(); item_id:=gen_random_uuid();
    address:='https://ejemplo.invalid/ficha/'||j;
    INSERT INTO flow_attempt VALUES(b,item_id,1,t-interval '45 minutes',200);
    INSERT INTO flow_receipt VALUES(b,item_id,1,'FG2',inst,'recorded',t-interval '44 minutes');
    IF j=1 THEN
      UPDATE flow_batch SET phase='paused' WHERE batch=b;
      UPDATE flow_batch SET phase='running' WHERE batch=b AND manifest=actor_id;
      IF NOT FOUND OR NOT EXISTS(SELECT FROM flow_receipt WHERE batch=b AND item=item_id)
      THEN RAISE EXCEPTION 'Reanudación sin recibo'; END IF;
      BEGIN
        INSERT INTO flow_attempt VALUES(b,item_id,2,t,200);
        RAISE EXCEPTION 'Se repitió un ítem confirmado';
      EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Intento no admisible' THEN RAISE; END IF; END;
      BEGIN
        UPDATE flow_control SET budget=1 WHERE station='FG2';
        INSERT INTO flow_attempt VALUES(b,gen_random_uuid(),1,t,200);
        RAISE EXCEPTION 'Se reinició la cuota';
      EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Intento no admisible' THEN RAISE; END IF; END;
    END IF;
    INSERT INTO intake VALUES(cap,b,item_id,src,inst,address,t-interval '45 minutes',sha256(convert_to(address,'UTF8')),
      gen_random_uuid(),ARRAY[current_date+45,current_date+46,current_date+47],t+interval '20 days');
    FOREACH step IN ARRAY ARRAY['normalized','enriched','classified'] LOOP
      INSERT INTO stage_result VALUES(cap,step,1,1,true,gen_random_uuid(),actor_id,NULL,t-interval '43 minutes',
        CASE WHEN step='classified' THEN cat END,step='classified',CASE WHEN step='classified' THEN '{"name":"source"}'::jsonb ELSE '{}' END);
    END LOOP;
  END LOOP;
  UPDATE flow_batch SET phase='done' WHERE batch=b;
  FOR j IN 1..2 LOOP
    cid:=gen_random_uuid();
    address:='https://ejemplo.invalid/ficha/'||j;
    SELECT capture_id,item,raw_hash INTO STRICT cap,item_id,raw FROM intake WHERE url=address;
    INSERT INTO courses(id,institution_id,category_id,name,slug,url,created_at,updated_at)
      VALUES(cid,inst,cat,'Captura','ficha-'||j,address,t-interval '42 minutes',t-interval '42 minutes');
    IF j=1 THEN
      INSERT INTO course_state VALUES(cid,inst,address,cap,1,1,false,'pending','{name}','{}',actor_id,gen_random_uuid(),'pendiente');
      BEGIN
        UPDATE course_state SET active=true,version=2,request_id=gen_random_uuid() WHERE course_id=cid;
        RAISE EXCEPTION 'Admisión incompleta';
      EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Estado de curso incompatible' THEN RAISE; END IF; END;
      UPDATE course_state SET active=true,quality='complete',missing='{}',version=2,
        request_id=gen_random_uuid(),reason='admisión' WHERE course_id=cid;
    ELSE
      INSERT INTO course_state VALUES(cid,inst,address,cap,1,1,true,'complete','{}','{}',actor_id,gen_random_uuid(),'clasificado');
    END IF;
    PERFORM pg_temp.probar((SELECT active FROM course_state WHERE course_id=cid)
      AND NOT EXISTS(SELECT FROM decision WHERE course_id=cid),'primera admisión sin publicación');
    UPDATE course_state SET manual='{"name":"Revisión del editor","price_pen":150}',version=version+1,
      actor=editor,request_id=gen_random_uuid(),reason='corrección' WHERE course_id=cid;
    FOR eid IN (2*j-1)..least(2*j,3) LOOP
      INSERT INTO edition VALUES(eid,cid,current_date+44+eid,'America/Lima','Calendario de ensayo');
      INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason,recorded_at)
        VALUES(cid,eid,1,editor,gen_random_uuid(),'guardado',t-interval '30 minutes') RETURNING digest INTO h;
      PERFORM pg_temp.probar(NOT evidence_current(eid) AND
        (SELECT snapshot->>'name' FROM revision WHERE edition_id=eid)='Revisión del editor','guardar no publica');
      IF eid=1 THEN
        FOREACH bad IN ARRAY ARRAY['fecha','huella','actor','URL','caducada','hora inventada'] LOOP
          BEGIN
            INSERT INTO observation VALUES(gen_random_uuid(),b,item_id,1,'initial',
              CASE WHEN bad='actor' THEN editor ELSE actor_id END,src,cid,eid,1,h,
              CASE WHEN bad='URL' THEN address||'x' ELSE address END,t-CASE WHEN bad='hora inventada' THEN interval '20 minutes' ELSE interval '45 minutes' END,
              CASE WHEN bad='caducada' THEN t ELSE t+interval '15 days' END,200,true,
              CASE WHEN bad='fecha' THEN current_date ELSE current_date+44+eid END,
              CASE WHEN bad='huella' THEN h ELSE raw END);
            RAISE EXCEPTION 'Se admitió evidencia ajena: %',bad;
          EXCEPTION WHEN raise_exception THEN
            IF SQLERRM NOT IN ('Observación sin contexto vigente','Evidencia inicial discordante') THEN RAISE; END IF;
          END;
        END LOOP;
      END IF;
      rid:=gen_random_uuid();
      INSERT INTO observation VALUES(rid,b,item_id,1,'initial',actor_id,src,cid,eid,1,h,address,t-interval '45 minutes',
        t+interval '15 days',200,true,current_date+44+eid,raw);
      -- La sentencia sigue abierta al vencer la decisión. Su hora inicial ya no acredita vigencia.
      IF eid=3 THEN
        BEGIN
          INSERT INTO decision VALUES(gen_random_uuid(),cid,eid,1,h,rid,'approve',NULL,editor,'breve',
            t-interval '10 minutes',clock_timestamp()+interval '400 milliseconds');
          PERFORM pg_temp.probar(agreed(eid) IS NOT NULL,'decisión breve no vigente');
          PERFORM pg_sleep(0.45);
          PERFORM pg_temp.probar(agreed(eid) IS NULL,'decisión vencida dentro de la sentencia');
          RAISE EXCEPTION 'Revertir caso de plazo' USING ERRCODE='P3099';
        EXCEPTION WHEN SQLSTATE 'P3099' THEN NULL; END;
      END IF;
      INSERT INTO decision VALUES(gen_random_uuid(),cid,eid,1,h,rid,'approve',NULL,editor,'aprobar',t-interval '10 minutes',t+interval '14 days');
      PERFORM pg_temp.probar(evidence_current(eid),'aprobación inicial solo FG2');
    END LOOP;
  END LOOP;
  INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason)
    SELECT course_id,edition_id,2,editor,gen_random_uuid(),'borrador posterior' FROM edition WHERE edition_id=1;
  PERFORM pg_temp.probar(evidence_current(1) AND evidence_current(2),'borrador sin desplazar aprobación');
  PERFORM pg_temp.probar((SELECT count(*)=3 AND bool_and(o.observed_at=f.captured_at AND o.status=200
    AND o.purpose='initial' AND o.observed_at<v.recorded_at AND o.valid_until<=f.evidence_until
    AND o.observed_digest=f.raw_hash AND o.observed_digest<>v.digest AND o.digest=v.digest AND a.observed_at=f.captured_at AND a.status=200)
    FROM observation o JOIN revision v USING(edition_id,revision_no,digest) JOIN intake f USING(capture_id)
    JOIN flow_attempt a ON (a.batch,a.item,a.attempt)=(o.batch,o.item,o.attempt)) AND
    (SELECT count(*)=2 FROM flow_attempt WHERE batch=b),'Dos HTTP de captura para tres fechas sin HTTP al guardar');
  PERFORM pg_temp.probar(NOT EXISTS(SELECT FROM revision WHERE snapshot ?| ARRAY['roi_months','view_count','comparison_count']),
    'Proyección de revisión');
  INSERT INTO flow_batch VALUES(gen_random_uuid(),'FG3',inst,src,actor_id,actor_id,'running',t-interval '5 minutes',statement_timestamp()+interval '5 minutes');
END $$;

CREATE FUNCTION pg_temp.vigilar(eid bigint, segundos int, http int, masivo boolean DEFAULT false,
  ronda uuid DEFAULT gen_random_uuid(), vence timestamptz DEFAULT NULL) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  b flow_batch:=(SELECT f FROM flow_batch f WHERE station='FG3');
  o observation:=(SELECT x FROM observation x WHERE edition_id=eid AND purpose='initial');
  item_id uuid:=gen_random_uuid(); stamp timestamptz:=(SELECT t FROM origen)+segundos*interval '1 second';
BEGIN
  INSERT INTO flow_attempt VALUES(b.batch,item_id,1,stamp,http);
  INSERT INTO observation VALUES(ronda,b.batch,item_id,1,'monitor',b.operator_hash,b.source_id,
    o.course_id,eid,o.revision_no,o.digest,o.url,stamp,coalesce(vence,o.valid_until),http,http=200,
    CASE WHEN http=200 THEN o.observed_date END,CASE WHEN http=200 THEN o.digest END,masivo);
END $$;

-- No se consume correo ni se escribe fuera de esta transacción.
CREATE FUNCTION pg_temp.solicitar(eid bigint, id uuid, address text, consent text DEFAULT 'aviso-v1')
  RETURNS uuid LANGUAGE sql AS $$
  SELECT request_information(id,request_id,edition_id,revision_no,digest,address,consent,clock_timestamp()+interval '2 hours')
  FROM decision WHERE edition_id=eid AND action='approve'
$$;
CREATE FUNCTION pg_temp.bloqueada(eid bigint) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  BEGIN
    PERFORM pg_temp.solicitar(eid,gen_random_uuid(),'otra@ejemplo.invalid');
    RAISE EXCEPTION 'Contacto de oferta no vigente';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Oferta no disponible' THEN RAISE; END IF; END;
  BEGIN
    UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=gen_random_uuid(),
      attempt_until=clock_timestamp()+interval '1 minute' WHERE delivery='queued' AND audience='admin'
      AND request_id IN (SELECT r.request_id FROM admin_privado.information_requests r JOIN decision d ON r.decision_id=d.request_id
        WHERE d.edition_id=eid);
    RAISE EXCEPTION 'Aviso sin vigencia o ausente';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Oferta no disponible' THEN RAISE; END IF; END;
END $$;

-- Vincular el export al corte privado sin volver a crear el curso ni abrir una vista pública.
-- CONSULTA_PRIVADA_006
SELECT request_id AS aprobacion FROM decision WHERE edition_id=1 AND action='approve' \gset
SELECT jsonb_build_object('point','referencia','data',jsonb_build_object(
    'approval',d.request_id,'round',o.round_id,'capture',f.capture_id,'rawHash',encode(f.raw_hash,'hex'),
    'captured',extract(epoch FROM f.captured_at)*1000000,'expires',extract(epoch FROM o.valid_until)*1000000,
    'decided',extract(epoch FROM d.decided_at)*1000000,'until',extract(epoch FROM d.valid_until)*1000000,
    'revisionHash',encode(v.digest,'hex'),'draftHash',encode(draft.digest,'hex'),
    'course',to_jsonb(c)||s.manual||jsonb_build_object('start_date',e.starts,'roi_months',NULL,
      'view_count',NULL,'comparison_count',NULL),
    'institution',jsonb_build_object('id',i.id,'slug',i.slug,'name',i.name),'category',to_jsonb(k)))
  FROM decision d JOIN observation o USING(round_id)
  JOIN edition e ON e.edition_id=d.edition_id JOIN courses c ON c.id=d.course_id
  JOIN course_state s ON s.course_id=c.id JOIN institutions i ON i.id=c.institution_id
  JOIN categories k ON k.id=c.category_id JOIN intake f ON f.capture_id=s.capture_id
  JOIN revision v ON v.edition_id=d.edition_id AND v.revision_no=d.revision_no
  JOIN revision draft ON draft.edition_id=d.edition_id AND draft.revision_no=2
  WHERE d.request_id=:'aprobacion';
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'inicial');
SAVEPOINT vigilancia;
DO $$ BEGIN PERFORM pg_temp.vigilar(1,0,200,false,gen_random_uuid(),clock_timestamp()+interval '1 day'); END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'vigente');
DO $$ BEGIN PERFORM pg_temp.vigilar(1,10,404); END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'404');
DO $$ BEGIN PERFORM pg_temp.vigilar(1,20,200); END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'sin_reaparicion');
ROLLBACK TO vigilancia;
DO $$ BEGIN PERFORM pg_temp.vigilar(1,0,410); END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'410');
ROLLBACK TO vigilancia;
DO $$ BEGIN PERFORM pg_temp.vigilar(1,0,503); END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'503');
ROLLBACK TO vigilancia;

-- Fallo real del segundo aviso. No sobreviven ni el primero ni la solicitud.
SAVEPOINT sin_acuse;
SET LOCAL ROLE sm_admin_reader;
ALTER TABLE admin_privado.notification_outbox ADD CONSTRAINT solo_primero CHECK(audience='admin');
SET LOCAL ROLE sm_catalog_owner;
DO $$
BEGIN
  BEGIN
    PERFORM pg_temp.solicitar(1,gen_random_uuid(),'uno@ejemplo.invalid');
    RAISE EXCEPTION 'Alta sin pareja';
  EXCEPTION WHEN check_violation THEN NULL; END;
  PERFORM pg_temp.probar(NOT EXISTS(SELECT FROM admin_privado.information_requests) AND
      NOT EXISTS(SELECT FROM admin_privado.notification_outbox),'retorno ante fallo de acuse');
END $$;
ROLLBACK TO sin_acuse;

DO $$
DECLARE
  ref uuid:=gen_random_uuid(); a decision; op uuid:=gen_random_uuid(); fault text;
BEGIN
  SELECT * INTO STRICT a FROM decision WHERE edition_id=1;
  FOREACH fault IN ARRAY ARRAY['edición','revisión','huella','plazo'] LOOP
    BEGIN
      PERFORM request_information(ref,a.request_id,CASE WHEN fault='edición' THEN 2 ELSE 1 END,
        CASE WHEN fault='revisión' THEN 2 ELSE 1 END, CASE WHEN fault='huella' THEN sha256('ajena'::bytea) ELSE a.digest END,
        'uno@ejemplo.invalid','aviso-v1',clock_timestamp()+CASE WHEN fault='plazo' THEN interval '-1 minute' ELSE interval '1 hour' END);
      RAISE EXCEPTION 'Referencia ajena aceptada';
    EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Referencia incompatible' THEN RAISE; END IF; END;
  END LOOP;
  BEGIN
    PERFORM pg_temp.solicitar(1,ref,'uno@ejemplo.invalid',NULL);
    RAISE EXCEPTION 'Sin versión de consentimiento';
  EXCEPTION WHEN not_null_violation THEN NULL; END;
  PERFORM pg_temp.probar(pg_temp.solicitar(1,ref,'uno@ejemplo.invalid')=ref,'alta única');
  PERFORM pg_temp.probar(pg_temp.solicitar(1,ref,'uno@ejemplo.invalid')=ref,'repetición');
  PERFORM pg_temp.probar(pg_temp.solicitar(1,gen_random_uuid(),' UNO@ejemplo.invalid ')=ref,'doble clic');
  BEGIN
    PERFORM pg_temp.solicitar(1,ref,'otro@ejemplo.invalid');
    RAISE EXCEPTION 'Identidad reutilizada';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Identidad de solicitud incompatible' THEN RAISE; END IF; END;
  -- Consulta privada del banco. La lectura por sesión Admin sigue cerrada.
  PERFORM pg_temp.probar((SELECT count(*)=2 AND count(DISTINCT n.event_id)=2 AND count(DISTINCT n.audience)=2
      AND bool_and(n.delivery='queued' AND r.attention='pending' AND d.request_id=a.request_id AND d.revision_no=1
        AND r.received_at<r.send_by AND r.send_by<=d.valid_until)
      FROM admin_privado.information_requests r JOIN decision d ON r.decision_id=d.request_id
      JOIN admin_privado.notification_outbox n ON n.request_id=r.request_id WHERE r.request_id=ref)
    AND (SELECT count(*)=1 FROM admin_privado.information_requests),'revisión aprobada, deduplicación y dos destinatarios');
  UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=op,attempt_until=clock_timestamp()+interval '60 seconds'
    WHERE request_id=ref AND audience='requester' AND delivery='queued';
  PERFORM pg_temp.probar(FOUND,'reserva');
  UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=gen_random_uuid(),attempt_until=clock_timestamp()+interval '60 seconds'
    WHERE request_id=ref AND audience='requester' AND delivery='queued';
  PERFORM pg_temp.probar(NOT FOUND,'un solo emisor');
  UPDATE admin_privado.notification_outbox SET delivery='uncertain' WHERE attempt_id=op;
  BEGIN
    UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=gen_random_uuid() WHERE attempt_id=op;
    RAISE EXCEPTION 'Reintento ante incertidumbre';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Transición de aviso incompatible' THEN RAISE; END IF; END;
  UPDATE admin_privado.notification_outbox SET delivery='accepted',ack_hash=sha256('acuse'::bytea) WHERE attempt_id=op;
  PERFORM pg_temp.probar((SELECT count(*)=1 FROM admin_privado.notification_outbox WHERE delivery='accepted' AND acknowledged_at IS NOT NULL)
    AND (SELECT count(*)=1 FROM admin_privado.notification_outbox WHERE delivery='queued' AND audience='admin'),'conciliación independiente');
  BEGIN
    UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=gen_random_uuid(),
      attempt_until=clock_timestamp()+interval '3 hours' WHERE delivery='queued';
    RAISE EXCEPTION 'Plazo excesivo';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Fuera de plazo' THEN RAISE; END IF; END;
END $$;

SAVEPOINT atencion;
DO $$
BEGIN
  UPDATE admin_privado.information_requests SET attention='handling' WHERE attention='pending';
  PERFORM pg_temp.probar(FOUND,'inicio de atención');
  UPDATE admin_privado.information_requests SET attention='closed' WHERE attention='handling';
  PERFORM pg_temp.probar(FOUND,'cierre de atención');
  BEGIN
    UPDATE admin_privado.information_requests SET attention='pending';
    RAISE EXCEPTION 'Reapertura indebida';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Solicitud inmutable' THEN RAISE; END IF; END;
  BEGIN
    UPDATE admin_privado.notification_outbox SET delivery='sending',attempt_id=gen_random_uuid(),
      attempt_until=clock_timestamp()+interval '1 minute' WHERE delivery='queued';
    RAISE EXCEPTION 'Aviso de solicitud cerrada';
  EXCEPTION WHEN no_data_found THEN NULL; END;
END $$;
ROLLBACK TO atencion;

SAVEPOINT retiro;
DO $$
BEGIN
  INSERT INTO decision SELECT gen_random_uuid(),course_id,edition_id,revision_no,digest,round_id,'withdraw',
    request_id,actor,'retiro',statement_timestamp(),NULL FROM decision WHERE edition_id=1;
  PERFORM pg_temp.bloqueada(1);
  PERFORM pg_temp.probar(pg_temp.solicitar(2,gen_random_uuid(),'uno@ejemplo.invalid') IS NOT NULL,'hermana vigente');
END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'retirada');
ROLLBACK TO retiro;


SAVEPOINT alternativas;
DO $$
BEGIN
  PERFORM pg_temp.vigilar(1,0,200,false,gen_random_uuid(),clock_timestamp()+interval '400 milliseconds');
  IF NOT evidence_current(1) THEN RAISE EXCEPTION 'Falta 200 vigente'; END IF;
  PERFORM require_offer(agreed(1));
  PERFORM pg_sleep(0.45);
  IF agreed(1) IS NULL OR evidence_current(1) THEN RAISE EXCEPTION 'Se aceptó vigilancia vencida'; END IF;
  PERFORM pg_temp.bloqueada(1);
END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'vencida');
ROLLBACK TO alternativas;
DO $$
BEGIN
  PERFORM pg_temp.vigilar(1,0,410);
  PERFORM pg_temp.vigilar(1,10,200);
  PERFORM pg_temp.probar(NOT evidence_current(1) AND (SELECT incident_at IS NULL FROM observation
    WHERE purpose='monitor' AND status=200),'200 reinicia sin republicar');
  PERFORM pg_temp.vigilar(1,259201,404);
  PERFORM pg_temp.probar((SELECT bool_and(active) FROM course_state),'sin herencia tras recuperación');
  INSERT INTO decision SELECT gen_random_uuid(),course_id,edition_id,revision_no,digest,round_id,'withdraw',
    request_id,actor,'retirar',statement_timestamp(),NULL FROM decision WHERE edition_id=1;
  BEGIN
    PERFORM pg_temp.vigilar(1,259202,410);
    RAISE EXCEPTION 'Aceptada ronda contra retirada';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Vigilancia sin aprobación exacta' THEN RAISE; END IF; END;
  PERFORM pg_temp.probar(agreed(1) IS NULL AND agreed(2) IS NOT NULL,'retiro selectivo');
END $$;
ROLLBACK TO alternativas;

DO $$
DECLARE
  t0 timestamptz:=(SELECT t FROM origen); x int;
BEGIN
  PERFORM pg_temp.vigilar(1,-1,503);
  PERFORM pg_temp.bloqueada(1);
  PERFORM pg_temp.probar(NOT evidence_current(1) AND NOT evidence_current(2) AND evidence_current(3)
    AND (SELECT incident_at IS NULL FROM observation WHERE purpose='monitor'),'503 sin gracia, otra URL intacta');
  PERFORM pg_temp.vigilar(1,0,404);
  PERFORM pg_temp.vigilar(2,30,503);
  FOREACH x IN ARRAY ARRAY[259199,259200,259201] LOOP
    PERFORM pg_temp.vigilar(1,x,410,x=259201);
    PERFORM pg_temp.probar((SELECT bool_and(active) FROM course_state) AND agreed(1) IS NOT NULL
      AND NOT evidence_current(1) AND evidence_current(3) AND
      (SELECT bool_and(incident_at=t0) FROM observation WHERE purpose='monitor' AND observed_at>=t0),
      'antes, al límite y fallo masivo');
  END LOOP;
END $$;
ROLLBACK TO alternativas;

DO $$
DECLARE n int; id uuid:=gen_random_uuid();
BEGIN
  PERFORM pg_temp.vigilar(1,0,404);
  PERFORM pg_temp.probar(NOT evidence_current(1) AND NOT evidence_current(2) AND evidence_current(3)
    AND (SELECT bool_and(active) FROM course_state),'primer 404 oculta sin baja');
  PERFORM pg_temp.vigilar(2,30,503);
  PERFORM pg_temp.vigilar(1,259199,404);
  PERFORM pg_temp.vigilar(2,259200,410);
  PERFORM pg_temp.probar((SELECT bool_and(active) FROM course_state),'72 h exactas');
  SELECT count(*) INTO n FROM flow_receipt;
  BEGIN
    PERFORM pg_temp.vigilar(1,259201,410,false,(SELECT request_id FROM editorial_log LIMIT 1));
    RAISE EXCEPTION 'Baja sin auditoría';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  PERFORM pg_temp.probar((SELECT count(*)=n FROM flow_receipt) AND
    (SELECT bool_and(active) FROM course_state),'fallo atómico de baja');
  PERFORM pg_temp.vigilar(1,259201,410,false,id);
  PERFORM pg_temp.bloqueada(1);
  PERFORM pg_temp.probar((SELECT NOT active FROM course_state WHERE request_id=id) AND
    (SELECT count(*)=1 FROM editorial_log WHERE request_id=id AND action='source_down') AND
    (SELECT count(*)=1 FROM flow_receipt WHERE round_id=id) AND NOT evidence_current(1)
    AND NOT evidence_current(2) AND evidence_current(3),'baja, evento, recibo y aislamiento');
  BEGIN
    PERFORM pg_temp.vigilar(1,259202,200);
    RAISE EXCEPTION 'Reaparición tras 200';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Observación sin contexto vigente' THEN RAISE; END IF; END;
  BEGIN
    UPDATE course_state SET active=true,version=version+1,request_id=gen_random_uuid() WHERE NOT active;
    RAISE EXCEPTION 'Reaparición por reingesta';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Estado de curso incompatible' THEN RAISE; END IF; END;
END $$;
EXECUTE consulta(ARRAY[:'aprobacion'::uuid],'baja');
SET CONSTRAINTS ALL IMMEDIATE;
SELECT (SELECT count(*) FROM institution_profiles WHERE is_active),
 (SELECT count(*) FROM edition),(SELECT count(*) FROM intake),
 (SELECT count(*) FROM decision WHERE action='approve'),
 (SELECT count(*) FROM admin_privado.information_requests),(SELECT count(*) FROM admin_privado.notification_outbox),
 (SELECT count(*) FROM editorial_log WHERE action='source_down'),
 (SELECT count(*) FROM admin_privado.notification_outbox WHERE delivery='accepted');
ROLLBACK;
