-- Solo en clúster efímero por socket. El reloj y los perfiles de ensayo
-- se sustituyen en la transacción que se revierte al terminar.
BEGIN;
SET LOCAL search_path=catalogo_privado,pg_catalog;
SET LOCAL timezone='UTC';
CREATE TEMP TABLE qa_i AS TABLE institutions; CREATE TEMP TABLE qa_p AS TABLE institution_profiles;
DO $d$ DECLARE f regprocedure;BEGIN
 FOREACH f IN ARRAY ARRAY['routine_step(text,jsonb)'::regprocedure,'routine_cut(uuid,bytea)'::regprocedure] LOOP
 EXECUTE replace(replace(replace(pg_get_functiondef(f),'institution_profiles ','pg_temp.qa_p '),'institutions ','pg_temp.qa_i '),'clock_timestamp()', 'current_setting(''qa.t'')::timestamptz');
 END LOOP;
END $d$;
ALTER TABLE routine_run ALTER COLUMN began SET DEFAULT current_setting('qa.t')::timestamptz;
UPDATE qa_i SET website_url='https://'||slug||'.invalid/';
UPDATE qa_p p SET seed_urls=jsonb_build_array(i.website_url||'curso') FROM qa_i i WHERE i.id=p.institution_id;
INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing,institution,publish_until,pair_hash)
SELECT trim(trailing '/' from i.website_url),i.website_url||'curso',false,jsonb_build_array(jsonb_build_object('institution',i.id,'topic','Datos','url',i.website_url||'curso','slug','curso-'||i.slug,'course',gen_random_uuid(),'category_name','Datos','category',gen_random_uuid(),'edition','1','zone','America/Lima','authority','Ensayo')),true,'2090-01-01',@Q,2,i.id,'2090-01-01',
sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
FROM qa_i i JOIN qa_p p ON p.institution_id=i.id ORDER BY i.slug LIMIT @N;
INSERT INTO flow_control(station,max_attempts,budget) VALUES('FG2',1,1),('FG3',1,1) ON CONFLICT DO NOTHING;
UPDATE flow_control SET maintenance=false,local_minute=CASE station WHEN 'FG2' THEN 0 ELSE 360 END,configured_at='2027-01-01',week_mask=127,last_sunday=false,last_slot=null,requested_at=null WHERE station IN ('FG2','FG3');
CREATE FUNCTION pg_temp.vis(t timestamptz) returns integer language plpgsql as $$
BEGIN
 PERFORM set_config('qa.t',t::text,true);
 RETURN (select sum(jsonb_array_length(routine_cut(institution,sha256(convert_to('service-016/'||encode(pair_hash,'hex'),'UTF8')))->'rows')) from routine_source);
END$$;
create temp table stats(day int,midnight int,after2 int,before3 int,after3 int,n3 int,secs int);
DO $d$
DECLARE t timestamptz; expected int; addr_job uuid; patch text; shortage int; t0 timestamptz; st text; a jsonb; c jsonb; b jsonb; z jsonb; m int; h int; w int;
BEGIN
SELECT (v->>'shortfall')::int INTO STRICT shortage FROM jsonb_array_elements(schedule_status()) v WHERE v->>'station'='FG2';
IF shortage IS DISTINCT FROM (CASE WHEN @Q=1 THEN @N ELSE 0 END) THEN RAISE EXCEPTION 'déficit %', shortage; END IF;
FOR i IN 1..(3*least(@N,6)) LOOP
 t0:='2027-02-01 00:00-05'::timestamptz+(i-1)*interval '1 day';
 m:=pg_temp.vis(t0);
 FOREACH st IN ARRAY ARRAY['FG2','FG3'] LOOP
 t:=t0+case when st='FG2' then interval '0' else interval '6 hours' end;
 IF st='FG3' THEN w:=pg_temp.vis(t); END IF;
 PERFORM set_config('qa.t',t::text,true);
 c:=routine_step('poll',jsonb_build_object('station',st));
 IF c->>'slot' IS DISTINCT FROM 'calendar' THEN raise exception 'slot %',c; END IF;
 FOR j IN 1..100 LOOP
 IF st='FG3' AND j IN (11,21) AND @N=28 THEN
   a:=c||jsonb_build_object('station',st,'seq',j);
   IF (routine_step('park',a)->>'parked') IS DISTINCT FROM 'true' THEN RAISE EXCEPTION 'reserva'; END IF;
   IF routine_step('poll','{"station":"FG3"}')<>'null' THEN RAISE EXCEPTION 'se adelantó'; END IF;
   t:=date_trunc('minute',t)+interval '1 minute';
   PERFORM set_config('qa.t',t::text,true);
   c:=routine_step('poll','{"station":"FG3"}');
   IF c->>'run' IS DISTINCT FROM a->>'run' OR (c->>'seq')::int IS DISTINCT FROM j
     OR (c->>'segment')::int IS DISTINCT FROM j/10 THEN RAISE EXCEPTION 'cursor %',c; END IF;
   IF routine_step('poll','{"station":"FG3"}')<>'null' THEN RAISE EXCEPTION 'reserva duplicada'; END IF;
 END IF;
 a:=c||jsonb_build_object('station',st,'seq',j);
 b:=routine_step('take',a);
 IF b='null'::jsonb THEN
 IF st='FG2' THEN IF j<>1+(CASE WHEN @Q<2 THEN 0 ELSE (@N+5)/6 END) THEN raise exception 'FG2 %',j; END IF; h:=pg_temp.vis(t);
 IF @N=3 AND @Q=2 AND i=9 THEN
 -- Una recaptura cambiada o con veto impide usar la pareja anterior.
 SELECT job INTO STRICT addr_job FROM routine_run WHERE station='FG2' ORDER BY began DESC LIMIT 1;
 FOREACH patch IN ARRAY ARRAY['{"hash":"distinto"}','{"fields":{}}','{"state":"review"}','{"issue":"evidence"}'] LOOP
   BEGIN
     UPDATE routine_run SET result=result||patch::jsonb WHERE job=addr_job;
     IF pg_temp.vis(t0+interval '1 hour')<>2 THEN RAISE EXCEPTION 'veto %',patch; END IF;
     RAISE SQLSTATE 'Z0001';
   EXCEPTION WHEN SQLSTATE 'Z0001' THEN NULL; END;
 END LOOP;
 END IF;
 ELSE INSERT INTO stats VALUES(i,m,h,w,pg_temp.vis(t),j-1,extract(epoch from t-t0)::int-21600);END IF;
 EXIT;
 END IF;
 t:=t+interval '1 second'; PERFORM set_config('qa.t',t::text,true);
 z:=routine_step('finish',a||jsonb_build_object('job',b->'job','data',jsonb_build_object('status',200,'hash',repeat('a',64),'fields',(b->'rule')||'{"name":"Curso QA","mode":"Virtual","duration":"4 horas","start":"2080-01-01","price_status":"consultar"}'::jsonb)));
 IF z->>'state' NOT IN ('qualified','current') THEN raise exception 'estado %',z;END IF;
 t:=t+make_interval(secs=>(b->>'spacing')::int);PERFORM set_config('qa.t',t::text,true);
 END LOOP;
 END LOOP;
 expected:=CASE WHEN @Q=1 THEN 0 ELSE least(@N,i*((@N+5)/6)) END;
 IF NOT EXISTS(SELECT FROM stats WHERE day=i AND after2=midnight AND before3=midnight
     AND after3=expected AND n3=expected) THEN RAISE EXCEPTION 'continuidad %',i; END IF;
END LOOP;
IF EXISTS(SELECT FROM routine_run GROUP BY source,(began AT TIME ZONE 'America/Lima')::date HAVING count(*)>@Q)
  OR (@Q=2 AND (SELECT min(n) FROM (SELECT count(*) n FROM routine_run WHERE station='FG2' GROUP BY source) z)<3)
  THEN RAISE EXCEPTION 'cuota o rotación'; END IF;
IF @N=3 AND @Q=2 THEN
 -- El último turno tuvo tres lecturas a +1, +4 y +7. Se comprueban ambos bordes.
 t:=t0+interval '30 hours';
 IF pg_temp.vis(t+interval '0.999 second')<>3 OR pg_temp.vis(t+interval '1 second')<>2
    OR pg_temp.vis(t+interval '30 seconds')<>0 THEN RAISE EXCEPTION 'caducidad'; END IF;
 -- Adelanto puntual de la misma hora editable en el banco, sin otro disparador.
 UPDATE flow_control SET local_minute=359 WHERE station='FG3';
 t:=t-interval '1 minute';
 IF pg_temp.vis(t)<>3 THEN RAISE EXCEPTION 'margen'; END IF;
 c:=routine_step('poll','{"station":"FG3"}');
 FOR j IN 1..3 LOOP
   a:=c||jsonb_build_object('station','FG3','seq',j);
   b:=routine_step('take',a);
   IF b->>'job' IS NULL THEN RAISE EXCEPTION 'falta monitor'; END IF;
   SELECT result-'state'-'since' INTO STRICT z FROM routine_run WHERE address=b->>'url'
     AND station='FG3' AND finished IS NOT NULL ORDER BY began DESC LIMIT 1;
   t:=t+interval '1 second';PERFORM set_config('qa.t',t::text,true);
   PERFORM routine_step('finish',a||jsonb_build_object('job',b->'job','data',z));
   t:=t+interval '2 seconds';PERFORM set_config('qa.t',t::text,true);
 END LOOP;
 IF routine_step('take',a||'{"seq":4}')<>'null'::jsonb OR pg_temp.vis(t+interval '90 seconds')<>3 THEN
   RAISE EXCEPTION 'renovación'; END IF;
END IF;
END $d$;
select @N,@Q,* from stats order by day;
select 'rotation',@N,@Q,count(distinct source),count(*) from routine_run where station='FG2';
select 'quota',max(n) from (select source,(began at time zone 'America/Lima')::date,count(*) n from routine_run group by 1,2) x;
ROLLBACK;
