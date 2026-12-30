-- Complemento de flujo.sql. Solo se desplazan los antecedentes de prueba.
-- La observación final pasa por las operaciones originales de 007 con su reloj normal.
BEGIN;
DO $$ BEGIN
  IF current_database() NOT IN ('replay_lab','catalog_lab') OR current_setting('listen_addresses')<>''
    OR current_setting('cluster_name') !~ '^sm_lab_[a-f0-9-]{36}$' OR inet_server_addr() IS NOT NULL
  THEN RAISE EXCEPTION 'Fuera del banco PG17'; END IF;
END $$;
GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
SET LOCAL ROLE sm_catalog_owner;
SET LOCAL search_path=pg_catalog,catalogo_privado;
DO $$
DECLARE
  t timestamptz:=statement_timestamp()-interval '259201 seconds';
  inst uuid:=(SELECT id FROM institutions WHERE is_active);
  cat uuid:=gen_random_uuid(); src uuid:=gen_random_uuid(); b uuid:=gen_random_uuid();
  item_id uuid:=gen_random_uuid(); cap uuid:=gen_random_uuid(); cid uuid:=gen_random_uuid();
  rid uuid:=gen_random_uuid(); approved uuid:=gen_random_uuid();
  actor_id bytea:=sha256('operador'::bytea); editor bytea:=sha256('editor'::bytea);
  address text:='https://ejemplo.invalid/gracia/'; step text; h bytea; raw bytea:=sha256('ficha'::bytea);
  second_id uuid:=gen_random_uuid(); second_round uuid:=gen_random_uuid(); second_hash bytea;
  stamp timestamptz; rec record; task jsonb;
BEGIN
  INSERT INTO flow_control VALUES('FG1',false,false,1,1),('FG2',false,false,1,1),('FG3',false,false,1,8);
  INSERT INTO flow_batch VALUES(b,'FG1',inst,NULL,actor_id,actor_id,'running',t-interval '1 hour',clock_timestamp()+interval '1 minute');
  INSERT INTO flow_attempt VALUES(b,item_id,1,t-interval '55 minutes',200);
  INSERT INTO flow_receipt VALUES(b,item_id,1,'FG1',inst,'recorded',t-interval '54 minutes');
  INSERT INTO source_proposal SELECT src,inst,b,item_id,'https://ejemplo.invalid',sha256(convert_to(to_jsonb(ip)::text,'UTF8')),
    t-interval '53 minutes',NULL,NULL,NULL,NULL,sha256('índice'::bytea),address FROM institution_profiles ip WHERE institution_id=inst;
  UPDATE flow_batch SET phase='done' WHERE batch=b;
  UPDATE source_proposal SET approval_id=gen_random_uuid(),approved_by=editor,approved_at=t-interval '52 minutes',
    valid_until=t+interval '21 days' WHERE source_id=src;
  b:=gen_random_uuid();
  INSERT INTO categories VALUES(cat,'Laboratorio');
  INSERT INTO flow_batch VALUES(b,'FG2',inst,src,actor_id,actor_id,'running',t-interval '50 minutes',clock_timestamp()+interval '1 minute');
  INSERT INTO flow_attempt VALUES(b,item_id,1,t-interval '45 minutes',200);
  INSERT INTO flow_receipt VALUES(b,item_id,1,'FG2',inst,'recorded',t-interval '44 minutes');
  INSERT INTO intake VALUES(cap,b,item_id,src,inst,address,t-interval '45 minutes',raw,gen_random_uuid(),ARRAY[current_date+45,current_date+46],t+interval '7 days');
  FOREACH step IN ARRAY ARRAY['normalized','enriched','classified'] LOOP
    INSERT INTO stage_result VALUES(cap,step,1,1,true,gen_random_uuid(),actor_id,NULL,t-interval '43 minutes',
      CASE WHEN step='classified' THEN cat END,step='classified',CASE WHEN step='classified' THEN '{"name":"source"}'::jsonb ELSE '{}' END);
  END LOOP;
  INSERT INTO courses(id,institution_id,category_id,name,slug,url,mode,duration,created_at,updated_at)
    VALUES(cid,inst,cat,'Prueba','gracia',address,'Virtual','6 horas',t-interval '42 minutes',t-interval '42 minutes');
  INSERT INTO course_state VALUES(cid,inst,address,cap,1,1,true,'complete','{}','{}',actor_id,gen_random_uuid(),'clasificado');
  INSERT INTO edition VALUES(1,cid,current_date+45,'America/Lima','Calendario de ensayo');
  INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason,recorded_at)
    VALUES(cid,1,1,editor,gen_random_uuid(),'guardado',t-interval '30 minutes') RETURNING digest INTO h;
  INSERT INTO observation VALUES(rid,b,item_id,1,'initial',actor_id,src,cid,1,1,h,address,t-interval '45 minutes',
    t+interval '7 days',200,true,current_date+45,raw);
  PERFORM set_config('sm.panel_role','admin',true);
  PERFORM set_config('sm.panel_actor',encode(editor,'hex'),true);
  INSERT INTO decision VALUES(approved,cid,1,1,h,rid,'approve',NULL,editor,'aprobar',t-interval '10 minutes',t+interval '6 days');
  -- Una captura con dos fechas verificadas. Se usan los disparadores de 006 y 007.
  INSERT INTO edition VALUES(2,cid,current_date+46,'America/Lima','Calendario de ensayo');
  INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason,recorded_at)
    VALUES(cid,2,1,editor,gen_random_uuid(),'segunda fecha',t-interval '30 minutes') RETURNING digest INTO second_hash;
  INSERT INTO observation VALUES(second_round,b,item_id,1,'initial',actor_id,src,cid,2,1,second_hash,address,t-interval '45 minutes',
    t+interval '7 days',200,true,current_date+46,raw);
  INSERT INTO decision VALUES(second_id,cid,2,1,second_hash,second_round,'approve',NULL,editor,
    'segunda edición aprobada',t-interval '10 minutes',t+interval '6 days');
  PERFORM set_config('sm.test_both',edition_cut(inst,decode(pair_context(inst)->>'pair','hex'))::text,true);
  INSERT INTO decision VALUES(gen_random_uuid(),cid,2,1,second_hash,second_round,'withdraw',second_id,editor,
    'retirar solo la segunda edición',t-interval '9 minutes',NULL);
  PERFORM set_config('sm.test_one',edition_cut(inst,decode(pair_context(inst)->>'pair','hex'))::text,true);
  UPDATE flow_batch SET phase='done' WHERE batch=b;
  IF live_edition(approved) IS NULL THEN RAISE EXCEPTION 'Sin decisión inicial'; END IF;
  b:=gen_random_uuid();
  INSERT INTO flow_batch VALUES(b,'FG3',inst,src,actor_id,actor_id,'running',t-interval '5 minutes',clock_timestamp()+interval '1 minute');
  FOR rec IN SELECT * FROM (VALUES(-1,503),(0,404),(259199,410),(259200,404)) x(seconds,code) LOOP
    item_id:=gen_random_uuid(); stamp:=t+rec.seconds*interval '1 second';
    INSERT INTO flow_attempt VALUES(b,item_id,1,stamp,rec.code);
    INSERT INTO observation VALUES(gen_random_uuid(),b,item_id,1,'monitor',actor_id,src,cid,1,1,h,address,stamp,
      t+interval '5 days',rec.code,false,NULL,NULL,false);
    IF live_edition(approved) IS NOT NULL OR NOT (SELECT active FROM course_state WHERE course_id=cid)
      OR (SELECT incident_at FROM observation WHERE item=item_id) IS DISTINCT FROM (CASE WHEN rec.seconds>=0 THEN t END)
    THEN RAISE EXCEPTION 'Gracia incoherente'; END IF;
  END LOOP;
  UPDATE flow_batch SET phase='done' WHERE batch=b;
  task:=jsonb_build_object('institution',inst,'station','FG3','actor',encode(actor_id,'hex'),'job',gen_random_uuid(),
    'pair',pair_context(inst)->>'pair','source',src,'url',address,'approval',approved,'massFailure',false);
  PERFORM admit_station(task);
  PERFORM set_config('sm.test_job',task::text,true);
END $$;
-- Una segunda sentencia, tal como exige el puerto de operación tras la admisión.
DO $$
DECLARE task jsonb:=current_setting('sm.test_job')::jsonb;
  approved uuid:=(task->>'approval')::uuid; result jsonb;
BEGIN
  result:=run_station(task||'{"status":410}'::jsonb);
  IF (result->>'down')::boolean IS NOT TRUE OR EXISTS(SELECT FROM course_state WHERE active)
    OR NOT EXISTS(SELECT FROM editorial_log WHERE request_id=(result->>'round')::uuid AND action='source_down')
    OR NOT EXISTS(SELECT FROM flow_receipt WHERE round_id=(result->>'round')::uuid)
    OR live_edition(approved) IS NOT NULL THEN RAISE EXCEPTION 'Falta baja'; END IF;
  -- Tras la baja ni una nueva ronda ni una recaptura pueden resucitar la fuente.
  FOR i IN 1..2 LOOP
    BEGIN
      PERFORM admit_station(task||jsonb_build_object('station',CASE WHEN i=1 THEN 'FG3' ELSE 'FG2' END,'job',gen_random_uuid()));
      RAISE EXCEPTION 'Admisión tras baja';
    EXCEPTION WHEN raise_exception THEN
      IF SQLERRM<>'Sin permiso para la ficha' THEN RAISE; END IF;
    END;
  END LOOP;
END $$;
SELECT current_setting('sm.test_both') UNION ALL SELECT current_setting('sm.test_one');
ROLLBACK;
