\set ON_ERROR_STOP on
SET timezone='UTC';
SET statement_timeout='30s';
SET lock_timeout='2s';
DO $$
BEGIN
  IF current_setting('server_version_num')::int / 10000 <> 17 OR current_setting('listen_addresses') <> '' THEN
    RAISE EXCEPTION 'PG17 local sin TCP requerido';
  END IF;
END;
$$;
\ir fixture.sql

-- Confirm that the additive SQL can be rolled back on its predecessor.
BEGIN;
\ir ../../db/h2/editorial.sql
ROLLBACK;
DO $$
BEGIN
  IF to_regprocedure('public.h2_ingest_page(jsonb)') IS NOT NULL THEN
    RAISE EXCEPTION 'rollback incompleto';
  END IF;
END;
$$;
\ir ../../db/h2/editorial.sql
\ir ../../db/h2/editorial.sql

CREATE TEMP TABLE batch AS
SELECT n, jsonb_build_object(
  'id','20000000-0000-4000-8000-'||lpad(n::text,12,'0'),
  'institution_id','30000000-0000-4000-8000-000000000001',
  'category_id','40000000-0000-4000-8000-000000000001',
  'slug','curso-'||n,'url','https://curso.invalid/'||n,
  'name','Programa '||n,'mode',CASE WHEN n=1 THEN NULL ELSE 'Remoto' END,
  'duration',CASE WHEN n=1001 THEN 'Consultar' ELSE '8 horas' END,
  'start_date','2027-01-01','verified',true
) AS item FROM generate_series(1,1001) AS series(n);
GRANT SELECT ON batch TO service_role;
CREATE TEMP TABLE pages AS
 SELECT (n-1)/1000 AS page, jsonb_agg(item ORDER BY n) AS items FROM batch GROUP BY 1;
GRANT SELECT ON pages TO service_role;

SET SESSION AUTHORIZATION service_role;
DO $$
BEGIN
  IF current_user <> 'service_role' OR session_user <> current_user THEN RAISE EXCEPTION 'service role'; END IF;
  BEGIN
    PERFORM public.h2_ingest_page((SELECT jsonb_agg(item) FROM batch));
    RAISE EXCEPTION 'se admitieron más de 1000';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'CA3: página%' THEN RAISE; END IF;
  END;
  BEGIN
    PERFORM public.h2_ingest_page((SELECT jsonb_agg(item || '{"editorial_status":"published"}') FROM batch WHERE n=1));
    RAISE EXCEPTION 'se admitió publicación';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'CA3: identidad%' THEN RAISE; END IF;
  END;
  IF public.h2_ingest_page((SELECT items FROM pages WHERE page=0))
      <> '{"received":1000,"changed":1000,"pending":1}' THEN RAISE EXCEPTION 'primera página'; END IF;
END;
$$;
RESET SESSION AUTHORIZATION;
DO $$
BEGIN
  IF (SELECT count(*) FROM public.courses)<>1000 OR EXISTS (SELECT FROM public.courses_public_effective) THEN
    RAISE EXCEPTION 'pausa o publicación accidental';
  END IF;
END;
$$;
SET SESSION AUTHORIZATION service_role;
DO $$
BEGIN
  IF public.h2_ingest_page((SELECT items FROM pages WHERE page=0))->>'changed' <> '0'
    OR public.h2_ingest_page((SELECT items FROM pages WHERE page=1))
      <> '{"received":1,"changed":1,"pending":1}' THEN RAISE EXCEPTION 'reanudación'; END IF;
END;
$$;
RESET SESSION AUTHORIZATION;
CREATE TEMP VIEW physical_rows AS
 SELECT 'courses' AS source,id,xmin::text AS row_xmin,ctid::text AS row_ctid,to_jsonb(c) AS data FROM public.courses c
 UNION ALL SELECT 'state',course_id,xmin::text AS row_xmin,ctid::text AS row_ctid,to_jsonb(s) FROM public.course_editorial_state s
 UNION ALL SELECT 'audit',id,xmin::text AS row_xmin,ctid::text AS row_ctid,to_jsonb(a) FROM public.course_editorial_audit a;
CREATE TEMP TABLE before_retry AS SELECT * FROM physical_rows;
SET SESSION AUTHORIZATION service_role;
DO $$
DECLARE page_record record;
BEGIN
  FOR page_record IN SELECT items FROM pages ORDER BY page LOOP
    IF public.h2_ingest_page(page_record.items)->>'changed' <> '0' THEN RAISE EXCEPTION 'repetición'; END IF;
  END LOOP;
END;
$$;
RESET SESSION AUTHORIZATION;
DO $$
BEGIN
  IF (SELECT count(*) FROM public.course_editorial_state WHERE quality_status='pending') <> 2
    OR (SELECT count(*) FROM public.course_editorial_state WHERE quality_status='complete') <> 999
    OR (SELECT count(*) FROM public.course_editorial_audit) <> 1001
    OR EXISTS (SELECT FROM public.course_editorial_state WHERE editorial_status <> 'pending_review')
    OR EXISTS (SELECT * FROM physical_rows EXCEPT SELECT * FROM before_retry)
    OR EXISTS (SELECT * FROM before_retry EXCEPT SELECT * FROM physical_rows)
    OR EXISTS (SELECT id FROM public.courses EXCEPT SELECT (item->>'id')::uuid FROM batch)
    OR EXISTS (SELECT (item->>'id')::uuid FROM batch EXCEPT SELECT id FROM public.courses)
  THEN RAISE EXCEPTION 'miembros, estados o escrituras'; END IF;
  BEGIN
    DELETE FROM public.course_editorial_audit;
    RAISE EXCEPTION 'borrado admitido';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM <> 'append-only' THEN RAISE; END IF;
  END;
END;
$$;

SET SESSION AUTHORIZATION anon;
DO $$
BEGIN
  IF current_user <> 'anon' OR session_user <> current_user OR EXISTS (SELECT FROM public.courses_public_effective)
     OR has_table_privilege(current_user,'public.course_editorial_state','SELECT')
     OR has_table_privilege(current_user,'public.leads','INSERT')
     OR has_function_privilege(current_user,'public.h2_ingest_page(jsonb)','EXECUTE')
     OR has_function_privilege(current_user,'public.h2_set_presentation(uuid,integer,date,integer,timestamptz,boolean)','EXECUTE')
  THEN RAISE EXCEPTION 'acceso público'; END IF;
  BEGIN
    PERFORM * FROM public.course_editorial_audit;
    RAISE EXCEPTION 'lectura interna';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
END;
$$;
RESET SESSION AUTHORIZATION;

-- Manual data belongs to the predecessor. The candidate must preserve it.
UPDATE public.course_editorial_state SET manual_overrides='{"name":"Título manual","mode":"Presencial"}',
   quality_status='complete',missing_fields='{}',manual_updated_at=now()
 WHERE course_id='20000000-0000-4000-8000-000000000001';
CREATE TEMP TABLE before_mfa_state AS SELECT * FROM public.course_editorial_state;
CREATE TEMP TABLE before_mfa_audit AS SELECT * FROM public.course_editorial_audit;
SET SESSION AUTHORIZATION authenticated;
SET request.jwt.claim.sub='10000000-0000-4000-8000-000000000001';
DO $$
DECLARE
  a uuid := '20000000-0000-4000-8000-000000000001';
  scenario text;
BEGIN
  IF current_user <> 'authenticated' OR session_user <> current_user
     OR public.admin_is_active_admin() IS NOT TRUE THEN
    RAISE EXCEPTION 'Se requiere un Admin activo para la prueba MFA';
  END IF;
  FOREACH scenario IN ARRAY ARRAY['ausente','null','aal1'] LOOP
    IF scenario = 'null' THEN
      PERFORM set_config('request.jwt.claims','{"aal":null}',true);
    ELSIF scenario = 'aal1' THEN
      PERFORM set_config('request.jwt.claims','{"aal":"aal1"}',true);
    END IF;
    IF public.admin_has_aal2() IS DISTINCT FROM (CASE WHEN scenario='aal1' THEN false ELSE NULL END) THEN
      RAISE EXCEPTION 'Contrato MFA inesperado: %', scenario;
    END IF;
    BEGIN
      PERFORM public.h2_set_presentation(a,1,'2027-05-01',1,now()+interval '1 day',true);
      RAISE EXCEPTION 'MFA % admitido', scenario;
    EXCEPTION WHEN insufficient_privilege THEN
      RAISE NOTICE 'Admin activo con MFA % denegado', scenario;
    END;
  END LOOP;
END;
$$;
SET request.jwt.claim.aal='aal2';
DO $$
DECLARE
  a uuid := '20000000-0000-4000-8000-000000000001';
  actor text;
BEGIN
  IF public.admin_has_aal2() IS NOT TRUE THEN RAISE EXCEPTION 'AAL2 no acreditado'; END IF;
  FOREACH actor IN ARRAY ARRAY['','10000000-0000-4000-8000-000000000003','10000000-0000-4000-8000-000000000004'] LOOP
    PERFORM set_config('request.jwt.claim.sub',actor,true);
    IF public.admin_is_active_admin() IS TRUE THEN RAISE EXCEPTION 'Identidad inválida admitida'; END IF;
    BEGIN
      PERFORM public.h2_set_presentation(a,1,'2027-05-01',1,now()+interval '1 day',true);
      RAISE EXCEPTION 'AAL2 sin Admin activo y listo admitido';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
  END LOOP;
END;
$$;
SET request.jwt.claim.sub='10000000-0000-4000-8000-000000000002';
DO $$
BEGIN
  IF current_user <> 'authenticated' OR session_user <> current_user THEN RAISE EXCEPTION 'rol'; END IF;
  BEGIN
    PERFORM public.h2_set_presentation('20000000-0000-4000-8000-000000000001',1,'2027-05-01',1,now()+interval '1 day',true);
    RAISE EXCEPTION 'editor autorizado';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  IF has_function_privilege(current_user,'public.h2_ingest_page(jsonb)','EXECUTE')
    OR has_table_privilege(current_user,'public.course_editorial_state','UPDATE')
    OR has_table_privilege(current_user,'public.leads','INSERT') THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$$;
RESET SESSION AUTHORIZATION;
DO $$
BEGIN
  IF EXISTS (SELECT * FROM public.course_editorial_state EXCEPT SELECT * FROM before_mfa_state)
     OR EXISTS (SELECT * FROM before_mfa_state EXCEPT SELECT * FROM public.course_editorial_state)
     OR EXISTS (SELECT * FROM public.course_editorial_audit EXCEPT SELECT * FROM before_mfa_audit)
     OR EXISTS (SELECT * FROM before_mfa_audit EXCEPT SELECT * FROM public.course_editorial_audit)
  THEN RAISE EXCEPTION 'Una denegación modificó versión, estado o auditoría'; END IF;
END;
$$;
SET SESSION AUTHORIZATION authenticated;
SET request.jwt.claim.sub='10000000-0000-4000-8000-000000000001';
DO $$
DECLARE a uuid := '20000000-0000-4000-8000-000000000001';
BEGIN
  BEGIN
    PERFORM public.h2_set_presentation(a,1,'2027-05-01',-1,now()+interval '1 day',true);
    RAISE EXCEPTION 'prioridad negativa admitida';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'CA2: prioridad%' THEN RAISE; END IF;
  END;
  IF public.h2_set_presentation(a,1,'2027-05-01',1,now()+interval '1 day',true)<>2
  THEN RAISE EXCEPTION 'presentación'; END IF;
  BEGIN
    PERFORM public.h2_set_presentation(a,1,NULL,0,NULL,false);
    RAISE EXCEPTION 'versión antigua admitida';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'CA2: conflicto%' THEN RAISE; END IF;
  END;
  PERFORM public.fixture_transition(a,'published');
  PERFORM public.fixture_transition('20000000-0000-4000-8000-000000000002','published');
END;
$$;
RESET SESSION AUTHORIZATION;
CREATE TEMP TABLE published AS SELECT * FROM public.courses_public_effective;
SET SESSION AUTHORIZATION service_role;
DO $$
BEGIN
  IF (SELECT public.h2_ingest_page(jsonb_build_array(item || '{"name":"Nueva fuente","mode":"Remoto","start_date":"2027-08-01"}'))
          FROM batch WHERE n=1)->>'changed' <> '1'
  THEN RAISE EXCEPTION 'reingesta'; END IF;
END;
$$;
RESET SESSION AUTHORIZATION;
DO $$
DECLARE a uuid := '20000000-0000-4000-8000-000000000001';
BEGIN
  IF (SELECT count(*) FROM published)<>2
   OR NOT EXISTS (SELECT FROM public.course_editorial_state s WHERE s.course_id=a
      AND manual_overrides->>'name'='Título manual' AND field_sources->>'name'='manual'
      AND field_sources->>'start_date'='manual' AND lead_cta_enabled AND is_sponsored
      AND private.h2_effective_priority(s,now())=1 AND private.h2_effective_priority(s,now()+interval '1 day')=0)
   OR EXISTS (SELECT FROM public.leads)
   OR EXISTS (SELECT FROM public.courses_public_effective v FULL JOIN published p USING(id)
       WHERE p.id IS NULL OR v.id IS NULL OR (v.name,v.mode,v.duration,v.start_date)
       IS DISTINCT FROM (p.name,p.mode,p.duration,p.start_date)
       OR (v.id<>a AND v.updated_at IS DISTINCT FROM p.updated_at))
   OR NOT EXISTS (SELECT FROM public.courses_public_effective v JOIN published p USING(id)
        JOIN public.courses c USING(id) WHERE v.id=a AND v.updated_at>p.updated_at AND v.updated_at=c.updated_at)
  THEN RAISE EXCEPTION 'snapshot o procedencia'; END IF;
END;
$$;
CREATE TEMP TABLE before_removal AS SELECT * FROM public.courses_public_effective;
BEGIN;
SET LOCAL SESSION AUTHORIZATION authenticated;
SELECT public.fixture_transition('20000000-0000-4000-8000-000000000001','pending_review');
ROLLBACK;
DO $$
BEGIN
  IF EXISTS (SELECT * FROM public.courses_public_effective EXCEPT SELECT * FROM before_removal)
     OR EXISTS (SELECT * FROM before_removal EXCEPT SELECT * FROM public.courses_public_effective)
  THEN RAISE EXCEPTION 'reversión de retiro'; END IF;
END;
$$;
SET SESSION AUTHORIZATION authenticated;
SELECT public.fixture_transition('20000000-0000-4000-8000-000000000001','pending_review');
RESET SESSION AUTHORIZATION;
SET SESSION AUTHORIZATION anon;
DO $$
BEGIN
  IF (SELECT array_agg(id::text) FROM public.courses_public_effective)
     IS DISTINCT FROM ARRAY['20000000-0000-4000-8000-000000000002'] THEN RAISE EXCEPTION 'B no preservado'; END IF;
END;
$$;
RESET SESSION AUTHORIZATION;
