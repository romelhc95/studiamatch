DO $certificacion$
DECLARE
  table_name text;
  actual text;
  before_roles pg_auth_members[];
  marker oid:='public.studiamatch_version_certificacion'::regclass;
  original_acl aclitem[]:=(SELECT relacl FROM pg_class WHERE oid=marker);
BEGIN
  SET LOCAL search_path=pg_catalog;
  SET LOCAL lock_timeout='2s';
  IF current_setting('server_version_num')::int/10000<>17 OR session_user<>'postgres' OR current_user<>session_user
    OR current_setting('role')<>'none' OR current_setting('transaction_isolation')<>'read committed'
    OR NOT EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole AND rolbypassrls)
    OR current_setting('createrole_self_grant')<>''
  THEN RAISE EXCEPTION 'Instalador no compatible'; END IF;
  PERFORM pg_advisory_xact_lock(28031406);
  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF (((WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
 r AS (SELECT c.*,n.nspname||'.'||c.relname AS label FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.oid IN (SELECT oid FROM ns) OR n.nspname='public'),
 roles AS (SELECT * FROM pg_roles WHERE rolname IN ('sm_catalog_owner','sm_admin_reader')),
 api AS (SELECT oid,rolname,rolsuper FROM pg_roles WHERE rolname IN ('postgres','anon','authenticated','service_role',
   'supabase_storage_admin','supabase_realtime_admin','authenticator')),
 items(x) AS (
 SELECT jsonb_build_array('ns',nspname,pg_get_userbyid(nspowner),nspacl::text) FROM ns
 UNION ALL SELECT jsonb_build_array('role',rolname,rolsuper,rolcanlogin,rolbypassrls,rolinherit,rolcreaterole,rolcreatedb,rolreplication) FROM roles
 UNION ALL SELECT jsonb_build_array('grant',pg_get_userbyid(roleid),pg_get_userbyid(member),CASE WHEN roleid IN (SELECT oid FROM roles) THEN grantor=10 ELSE grantor='supabase_admin'::regrole END,
   admin_option,inherit_option,set_option)
   FROM pg_auth_members WHERE roleid IN (SELECT oid FROM roles) OR member IN (SELECT oid FROM roles)
    OR roleid IN (SELECT oid FROM api WHERE rolname<>'postgres')
    OR (roleid IN ('pg_read_all_data'::regrole,'pg_write_all_data'::regrole) AND member='postgres'::regrole)
 UNION ALL SELECT jsonb_build_array('api',a.rolname,a.rolsuper,
   has_schema_privilege(a.oid,'public','USAGE'),
   pg_has_role(a.oid,'pg_read_all_data','MEMBER'),
   pg_has_role(a.oid,'pg_write_all_data','MEMBER'),pg_has_role(a.oid,'authenticated','USAGE'),
   pg_has_role(a.oid,'authenticated','SET'),has_function_privilege(a.oid,to_regprocedure('public.admin_signed_rpc(text,jsonb,text)'),'EXECUTE'),
   EXISTS(SELECT FROM ns WHERE has_schema_privilege(a.oid,ns.oid,'USAGE,CREATE')),
   ARRAY(SELECT label FROM r WHERE relkind IN ('r','v') AND has_table_privilege(a.oid,r.oid,'SELECT') ORDER BY label COLLATE "C"))
 FROM api a
 UNION ALL SELECT jsonb_build_array('owner',oid::regrole::text,has_schema_privilege(oid,'public','CREATE'),
    has_schema_privilege(oid,'extensions','USAGE,CREATE'),has_database_privilege(oid,current_database(),'CREATE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE WITH GRANT OPTION')) FROM roles
 UNION ALL SELECT jsonb_build_array('rel',label,relkind,pg_get_userbyid(relowner),relacl::text,reloptions,relrowsecurity,relforcerowsecurity,
   CASE WHEN relkind='v' THEN pg_get_viewdef(oid,false) WHEN relkind='i' THEN pg_get_indexdef(oid) END) FROM r
 UNION ALL SELECT jsonb_build_array('att',label,attnum,attname,format_type(atttypid,atttypmod),attnotnull,
    attacl::text,attgenerated,attidentity,pg_get_expr(adbin,adrelid)) FROM r JOIN pg_attribute ON attrelid=r.oid
    LEFT JOIN pg_attrdef ON adrelid=attrelid AND adnum=attnum WHERE attnum>0
 UNION ALL SELECT jsonb_build_array('chk',label,conname,convalidated,pg_get_constraintdef(c.oid)) FROM r JOIN pg_constraint c ON conrelid=r.oid
 UNION ALL SELECT jsonb_build_array('trg',label,tgenabled,CASE WHEN NOT tgisinternal THEN pg_get_triggerdef(t.oid) END)
   FROM r JOIN pg_trigger t ON tgrelid=r.oid
 UNION ALL SELECT jsonb_build_array('rule',label,rulename,ev_enabled,pg_get_ruledef(w.oid)) FROM r JOIN pg_rewrite w ON ev_class=r.oid
   WHERE rulename<>'_RETURN'
 UNION ALL SELECT jsonb_build_array('rls',label,polname,polcmd,polpermissive,
   ARRAY(SELECT pg_get_userbyid(u) FROM unnest(polroles) u),pg_get_expr(polqual,polrelid),pg_get_expr(polwithcheck,polrelid))
   FROM r JOIN pg_policy ON polrelid=r.oid
 UNION ALL SELECT jsonb_build_array('fn',pg_get_functiondef(p.oid),pg_get_userbyid(proowner),proacl::text)
   FROM pg_proc p WHERE pronamespace IN (SELECT oid FROM ns) OR pronamespace='public'::regnamespace
)
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='a6b1dedbc60756dcfc0929c8661a0cb80b9b76c5b5d57749fbfc6591e60bf161' AND
 (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261228045454')) IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 006 exacta'; END IF;
  -- El recibo de contenido se coteja fuera de Git antes y después por el custodio.
  IF (SELECT count(*) FROM catalogo_privado.institutions)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles)<>28
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
       ON p.institution_id=i.id WHERE NOT i.is_active AND NOT p.is_active AND i.slug<>'h3req1-test-fixture-20261026')<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles WHERE jsonb_array_length(seed_urls)>0)<>19
    OR EXISTS(SELECT FROM catalogo_privado.courses) OR EXISTS(SELECT FROM catalogo_privado.categories)
    OR EXISTS(SELECT FROM catalogo_privado.flow_control) OR EXISTS(SELECT FROM catalogo_privado.fg1_institution_candidate)
  THEN RAISE EXCEPTION 'Falta corte 006 cerrado'; END IF;
  -- Grupos sin login ni miembros de aplicación. Nunca se conceden a roles de API.
  CREATE ROLE sm_cert_enrol NOLOGIN NOINHERIT;
  CREATE ROLE sm_cert_flow NOLOGIN NOINHERIT;
  CREATE ROLE sm_cert_approve NOLOGIN NOINHERIT;
  CREATE ROLE sm_cert_panel NOLOGIN NOINHERIT;
  CREATE ROLE sm_cert_site NOLOGIN NOINHERIT;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  GRANT sm_catalog_owner,sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  LOCK TABLE institutions,institution_profiles IN ACCESS EXCLUSIVE MODE;
  IF (SELECT count(*) FROM institutions)<>0 THEN RAISE EXCEPTION 'RLS ausente'; END IF;

-- Fragmento de la transacción privada. Ninguna estación ni pareja se activa aquí.
CREATE TABLE catalogo_privado.pair_event (
  order_id uuid PRIMARY KEY,
  institution_id uuid NOT NULL REFERENCES institution_profiles,
  active boolean NOT NULL UNIQUE, -- un único piloto, sin reactivar después del cierre
  origin text NOT NULL CHECK(origin ~ '^https://[a-z0-9.-]+$'),
  pair_hash bytea NOT NULL CHECK(octet_length(pair_hash)=32),
  operator_hash bytea NOT NULL CHECK(octet_length(operator_hash)=32),
  approver_hash bytea NOT NULL CHECK(octet_length(approver_hash)=32 AND approver_hash<>operator_hash),
  approval_hash bytea NOT NULL UNIQUE CHECK(octet_length(approval_hash)=32),
  previous_id uuid REFERENCES pair_event,
  CHECK(active=(previous_id IS NULL)),
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  transaction_id xid8 NOT NULL UNIQUE DEFAULT pg_current_xact_id()
);
ALTER TABLE pair_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE pair_event FORCE ROW LEVEL SECURITY;
REVOKE ALL ON pair_event FROM PUBLIC,anon,authenticated,service_role;
CREATE TRIGGER frozen BEFORE UPDATE OR DELETE OR TRUNCATE ON pair_event
  FOR EACH STATEMENT EXECUTE FUNCTION immutable();

-- La autorización se consume en la misma transacción, para las dos filas exactas.
CREATE FUNCTION catalogo_privado.guard_pair() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog,catalogo_privado,pg_temp AS $guard$
DECLARE who uuid;
BEGIN
  IF TG_OP<>'UPDATE' OR OLD.is_active=NEW.is_active OR
     to_jsonb(OLD)-'is_active'<>to_jsonb(NEW)-'is_active'
  THEN RAISE EXCEPTION 'Transición no permitida'; END IF;
  IF TG_TABLE_NAME='institutions' THEN who:=NEW.id; ELSE who:=NEW.institution_id; END IF;
  IF NOT EXISTS(SELECT FROM pair_event e WHERE e.transaction_id=pg_current_xact_id()
      AND e.institution_id=who AND e.active=NEW.is_active)
  THEN RAISE EXCEPTION 'Falta aprobación de par'; END IF;
  RETURN NEW;
END $guard$;
REVOKE ALL ON FUNCTION guard_pair() FROM PUBLIC,anon,authenticated,service_role;
-- El corte de 006 ya está completo. Ni siquiera una fila inactiva admite edición.
CREATE TRIGGER frozen_cut BEFORE INSERT OR DELETE OR TRUNCATE ON institutions
  FOR EACH STATEMENT EXECUTE FUNCTION immutable();
CREATE TRIGGER frozen_cut BEFORE INSERT OR DELETE OR TRUNCATE ON institution_profiles
  FOR EACH STATEMENT EXECUTE FUNCTION immutable();
CREATE TRIGGER require_pair BEFORE UPDATE ON institutions FOR EACH ROW EXECUTE FUNCTION guard_pair();
CREATE TRIGGER require_pair BEFORE UPDATE ON institution_profiles FOR EACH ROW EXECUTE FUNCTION guard_pair();
ALTER TABLE institutions DROP CONSTRAINT institutions_is_active_check;
ALTER TABLE institution_profiles DROP CONSTRAINT institution_profiles_is_active_check;

-- RLS forzada. Los únicos escritores son funciones privadas de los dueños NOLOGIN.
-- La habilitación de la pareja sigue requiriendo las políticas temporales por orden.
FOREACH table_name IN ARRAY ARRAY['institutions','institution_profiles','pair_event','categories','courses','course_state',
  'edition','revision','decision','observation','editorial_log','intake','source_proposal','stage_result',
  'fg1_institution_candidate','flow_control','flow_batch','flow_attempt','flow_receipt'] LOOP
  EXECUTE format('CREATE POLICY cert_read ON %I FOR SELECT TO sm_catalog_owner USING(true)',table_name);
  IF table_name NOT IN ('institutions','institution_profiles','pair_event','fg1_institution_candidate') THEN
    EXECUTE format('CREATE POLICY cert_add ON %I FOR INSERT TO sm_catalog_owner WITH CHECK(true)',table_name);
  END IF;
  IF table_name IN ('course_state','flow_control','flow_batch','source_proposal') THEN
    EXECUTE format('CREATE POLICY cert_change ON %I FOR UPDATE TO sm_catalog_owner USING(true)',table_name);
  END IF;
END LOOP;
GRANT USAGE ON SCHEMA catalogo_privado TO sm_cert_flow,sm_cert_approve,sm_cert_panel,sm_cert_site,sm_cert_enrol;
-- SELECT FOR SHARE / UPDATE también necesita una fila visible en la política UPDATE.
-- La escritura permanece denegada salvo la política temporal por orden del par.
CREATE POLICY cert_lock ON institutions FOR UPDATE TO sm_catalog_owner USING(true) WITH CHECK(false);
CREATE POLICY cert_lock ON institution_profiles FOR UPDATE TO sm_catalog_owner USING(true) WITH CHECK(false);
CREATE POLICY cert_lock ON intake FOR UPDATE TO sm_catalog_owner USING(true) WITH CHECK(false);

ALTER TABLE course_state ADD COLUMN archived boolean NOT NULL DEFAULT false;
ALTER TABLE flow_control ADD COLUMN maintenance boolean NOT NULL DEFAULT false,
 ADD COLUMN local_minute smallint CHECK(local_minute BETWEEN 0 AND 1439),
 ADD COLUMN last_slot date, ADD COLUMN configured_at timestamptz,
 ADD COLUMN engine jsonb CHECK(station='FG2' OR engine IS NULL);
CREATE FUNCTION catalogo_privado.schedule_status() RETURNS jsonb LANGUAGE sql
 SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
 SELECT jsonb_agg(jsonb_build_object('station',n,'paused',coalesce(maintenance,false),
  'minute',local_minute,'last',last_slot,'provider',engine->>'provider','model',engine->>'model',
  'configured',engine IS NOT NULL,'next',CASE WHEN local_minute IS NOT NULL AND NOT maintenance THEN
    (today+CASE WHEN last_slot>=today OR localtime_lima::time>=make_time(local_minute/60,local_minute%60,0) THEN 1 ELSE 0 END)
     +make_time(local_minute/60,local_minute%60,0) END) ORDER BY n)
 FROM unnest(ARRAY['FG1','FG2','FG3']) n LEFT JOIN flow_control ON station=n
 CROSS JOIN LATERAL (SELECT statement_timestamp() AT TIME ZONE 'America/Lima' localtime_lima) x
 CROSS JOIN LATERAL (SELECT localtime_lima::date today) y
$fn$;
CREATE FUNCTION catalogo_privado.engine_for(batch_id uuid) RETURNS jsonb LANGUAGE sql SECURITY DEFINER
 SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
 SELECT k.engine FROM flow_control k JOIN flow_batch b USING(station)
 WHERE b.batch=batch_id AND b.station='FG2' AND b.phase='running' AND b.lease_until>clock_timestamp()
 AND NOT k.maintenance AND NOT k.paused AND NOT k.circuit_open
$fn$;
REVOKE ALL ON FUNCTION schedule_status(),engine_for(uuid) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION engine_for(uuid) TO sm_cert_flow;

-- Puertos internos distintos para acreditar fuente y para procesar una sola observación.
-- Cada llamada FG lleva un manifiesto único. Nunca acepta fechas de observación del cliente.
CREATE FUNCTION catalogo_privado.pair_context(who uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE data jsonb;
BEGIN
  PERFORM pg_advisory_xact_lock_shared(28031406);
  SELECT jsonb_build_object('origin',a.origin,'seeds',p.seed_urls,'pair',encode(a.pair_hash,'hex'),
    'profile',to_jsonb(p)-'is_active') INTO STRICT data
  FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id
  JOIN pair_event a ON a.institution_id=i.id AND a.active
  WHERE i.id=who AND i.is_active AND p.is_active AND NOT EXISTS(SELECT FROM pair_event WHERE NOT active)
    AND a.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'));
  RETURN data;
END $fn$;

CREATE FUNCTION catalogo_privado.approve_origin(who uuid, proposal uuid, approval uuid, actor bytea, origin text,
  pair bytea, until_at timestamptz) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE ctx jsonb:=pair_context(who);
BEGIN
  IF (ctx->>'origin'=$5 AND decode(ctx->>'pair','hex')=pair AND approval IS NOT NULL
     AND actor IS NOT NULL AND isfinite(until_at) AND until_at>clock_timestamp()) IS NOT TRUE
  THEN RAISE EXCEPTION 'Origen no acreditado'; END IF;
  UPDATE source_proposal p SET approval_id=approval,approved_by=actor,approved_at=clock_timestamp(),valid_until=until_at
    WHERE p.institution_id=who AND p.source_id=proposal AND p.origin=$5 AND p.approval_id IS NULL;
  IF NOT FOUND THEN RAISE EXCEPTION 'Propuesta no disponible'; END IF;
  RETURN approval;
END $fn$;

-- Autorización independiente para una sola lectura y su recibo. El lector no
-- puede reabrir el circuito, ampliar la ventana ni cambiar de recurso.
CREATE FUNCTION catalogo_privado.job_key(q jsonb) RETURNS bytea LANGUAGE sql IMMUTABLE
  SET search_path=pg_catalog,pg_temp AS $fn$
  SELECT sha256(convert_to(jsonb_build_array(q->>'job',q->>'station',q->>'institution',
    q->>'actor',q->>'source',q->>'url',q->>'approval',q->>'pair',q->'massFailure')::text,'UTF8'))
$fn$;
CREATE FUNCTION catalogo_privado.admit_station(q jsonb) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE who uuid:=(q->>'institution')::uuid; ctx jsonb:=pair_context(who); st text:=q->>'station';
  src uuid:=(q->>'source')::uuid; address text:=q->>'url'; t timestamptz;
BEGIN
  PERFORM pg_advisory_xact_lock(28031407);
  t:=clock_timestamp();
  IF q ? 'mass' OR (st='FG3' AND jsonb_typeof(q->'massFailure') IS DISTINCT FROM 'boolean')
    THEN RAISE EXCEPTION 'Falta clasificación de la ronda'; END IF;
  IF (st IN ('FG1','FG2','FG3') AND q->>'pair'=ctx->>'pair' AND starts_with(address,(ctx->>'origin')||'/')
      AND address !~ '[[:cntrl:]#]' AND length(address)<=2048 AND (st='FG1')=(src IS NULL)
      AND CASE WHEN st='FG1' THEN (ctx->'seeds') ? address ELSE source_valid(src,who,address,t) END
      AND (st<>'FG3' OR EXISTS(SELECT FROM decision d JOIN course_state c USING(course_id)
        JOIN intake i USING(capture_id) WHERE d.request_id=(q->>'approval')::uuid AND d.request_id=agreed(d.edition_id)
        AND c.url=address AND i.source_id=src))) IS NOT TRUE THEN RAISE EXCEPTION 'Sin permiso para la ficha'; END IF;
  -- Un intento abandonado caduca sin generar una segunda observación.
  UPDATE flow_batch SET phase='failed' WHERE station=st AND phase='running' AND lease_until<=t;
  IF EXISTS(SELECT FROM flow_batch WHERE station=st AND phase='running') THEN RAISE EXCEPTION 'Lote en curso'; END IF;
  INSERT INTO flow_control(station,paused,circuit_open,max_attempts,budget) VALUES(st,false,false,1,1)
    ON CONFLICT(station) DO UPDATE SET paused=false,circuit_open=false WHERE NOT flow_control.maintenance;
  IF NOT FOUND THEN RAISE EXCEPTION 'Estación en mantenimiento'; END IF;
  IF q ? 'scheduled' THEN
    UPDATE flow_control SET last_slot=(t AT TIME ZONE 'America/Lima')::date
      WHERE station=st AND q->'scheduled'='true'
        AND local_minute=extract(hour FROM t AT TIME ZONE 'America/Lima')*60+extract(minute FROM t AT TIME ZONE 'America/Lima')
        AND (last_slot IS NULL OR last_slot<(t AT TIME ZONE 'America/Lima')::date);
    IF NOT FOUND THEN RAISE EXCEPTION 'Fuera de ventana o ya admitida'; END IF;
  END IF;
  INSERT INTO flow_batch VALUES((q->>'job')::uuid,st,who,src,job_key(q),decode(q->>'actor','hex'),'running',t,t+interval '1 minute');
  RETURN true;
END $fn$;
CREATE FUNCTION catalogo_privado.authorized_job(q jsonb) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE b flow_batch;
BEGIN
  PERFORM pg_advisory_xact_lock_shared(28031406);
  PERFORM pg_advisory_xact_lock(28031407);
  IF q ? 'mass' THEN RAISE EXCEPTION 'Clasificación ambigua'; END IF;
  SELECT * INTO STRICT b FROM flow_batch WHERE batch=(q->>'job')::uuid AND manifest=job_key(q) FOR UPDATE;
  PERFORM check_running(b);
  IF EXISTS(SELECT FROM flow_control WHERE station=b.station AND maintenance)
    THEN RAISE EXCEPTION 'Estación en mantenimiento'; END IF;
  IF b.station='FG3' AND NOT EXISTS(SELECT FROM decision d WHERE d.request_id=(q->>'approval')::uuid
     AND d.request_id=agreed(d.edition_id)) THEN RAISE EXCEPTION 'Ficha retirada'; END IF;
  RETURN true;
END $fn$;
REVOKE ALL ON FUNCTION job_key(jsonb),admit_station(jsonb),authorized_job(jsonb) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION admit_station(jsonb) TO sm_cert_approve;
GRANT EXECUTE ON FUNCTION authorized_job(jsonb) TO sm_cert_flow;

CREATE FUNCTION catalogo_privado.run_station(q jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
DECLARE
  who uuid:=(q->>'institution')::uuid; ctx jsonb:=pair_context(who);
  st text:=q->>'station'; job uuid:=(q->>'job')::uuid; src uuid:=(q->>'source')::uuid;
  url_in text:=q->>'url'; actor bytea:=decode(q->>'actor','hex'); response int:=(q->>'status')::int;
  t timestamptz; deadline timestamptz; event uuid:=gen_random_uuid(); att uuid:=gen_random_uuid();
  course uuid; category uuid; edition_no bigint; fields jsonb:=q->'fields'; start_on date;
  observed bytea:=decode(q->>'raw','hex'); d decision; result jsonb; ok boolean;
BEGIN
  IF (st IN ('FG1','FG2','FG3') AND jsonb_typeof(q)='object' AND q->>'pair'=ctx->>'pair'
    AND starts_with(url_in,(ctx->>'origin')||'/') AND url_in !~ '[[:cntrl:]#]' AND length(url_in)<=2048
    AND (st='FG1')=(src IS NULL) AND (st<>'FG1' OR (ctx->'seeds') ? url_in)
    AND octet_length(actor)=32 AND response BETWEEN 100 AND 599
    AND (response<>200 OR octet_length(observed)=32)) IS NOT TRUE
  THEN RAISE EXCEPTION 'Entrada FG no acreditada'; END IF;
  PERFORM pg_advisory_xact_lock(28031407);
  PERFORM authorized_job(q);
  t:=statement_timestamp();
  IF st<>'FG1' THEN
    SELECT least(valid_until,t+CASE WHEN st='FG2' THEN interval '7 days' ELSE interval '1 day' END) INTO STRICT deadline FROM source_proposal
      WHERE source_id=src AND origin=ctx->>'origin' AND source_valid(src,who,url_in,t);
  END IF;
  INSERT INTO flow_attempt VALUES(job,att,1,t,response);
  IF st<>'FG3' THEN
    INSERT INTO flow_receipt(batch,item,attempt,station,institution_id,outcome)
      VALUES(job,att,1,st,who,CASE WHEN response=200 THEN 'recorded' ELSE 'failed' END);
  END IF;
  IF st='FG1' AND response=200 THEN
    INSERT INTO source_proposal SELECT event,who,job,att,ctx->>'origin',sha256(convert_to(to_jsonb(p)::text,'UTF8')),t
      FROM institution_profiles p WHERE institution_id=who;
    result:=jsonb_build_object('proposal',event);
  ELSIF st='FG2' AND response=200 THEN
    course:=(fields->>'course')::uuid; category:=(fields->>'category')::uuid;
    edition_no:=(fields->>'edition')::bigint; start_on:=(fields->>'start')::date;
    IF (jsonb_typeof(fields)='object' AND fields-ARRAY['course','category','category_name','edition','name','slug','start',
        'zone','authority','price_pen','price_status','duration','description_long','mode','course_type']='{}'::jsonb
      AND NOT EXISTS(SELECT FROM jsonb_each(fields) f WHERE jsonb_typeof(f.value) NOT IN ('string','number','null'))
      AND category IS NOT NULL AND length(btrim(fields->>'category_name'))>0
      AND EXISTS(SELECT FROM pg_timezone_names WHERE name=fields->>'zone')
      AND start_on>=(t AT TIME ZONE (fields->>'zone'))::date AND (fields->>'start')=start_on::text
      AND coalesce((fields->>'price_pen')::numeric,0)>=0
      AND length(btrim(fields->>'name')) BETWEEN 1 AND 512) IS NOT TRUE
    THEN RAISE EXCEPTION 'Clasificación incompleta'; END IF;
    INSERT INTO intake VALUES(event,job,att,src,who,url_in,t,observed,(q->>'rawRef')::uuid,ARRAY[start_on],deadline);
    INSERT INTO categories VALUES(category,fields->>'category_name') ON CONFLICT(id) DO NOTHING;
    IF NOT EXISTS(SELECT FROM categories k WHERE k.id=category AND k.name=fields->>'category_name')
    THEN RAISE EXCEPTION 'Categoría discordante'; END IF;
    FOR result IN SELECT value FROM jsonb_array_elements(q->'stages') LOOP
      INSERT INTO stage_result(capture_id,stage,version,attempt,done,output_ref,output_hash,category_id,verified,field_sources)
        VALUES(event,result->>'stage',1,1,true,(result->>'ref')::uuid,decode(result->>'digest','hex'),
          CASE WHEN result->>'stage'='classified' THEN category END,result->>'stage'='classified',
          CASE WHEN result->>'stage'='classified' THEN jsonb_build_object('raw',encode(observed,'hex'),'origin',url_in)
               ELSE '{}'::jsonb END);
    END LOOP;
    INSERT INTO courses(id,institution_id,category_id,name,slug,url,price_pen,price_status,mode,duration,
      description_long,start_date,course_type,created_at,updated_at)
      VALUES(course,who,category,fields->>'name',fields->>'slug',url_in,(fields->>'price_pen')::numeric,
        fields->>'price_status',fields->>'mode',fields->>'duration',fields->>'description_long',start_on,fields->>'course_type',t,t);
    INSERT INTO course_state(course_id,institution_id,url,capture_id,stage_version,version,active,quality,missing,actor,request_id,reason)
      VALUES(course,who,url_in,event,1,1,true,'complete','{}',actor,gen_random_uuid(),'Recepción FG2');
    INSERT INTO edition VALUES(edition_no,course,start_on,fields->>'zone',fields->>'authority');
    INSERT INTO revision(course_id,edition_id,revision_no,actor,request_id,reason,recorded_at)
      VALUES(course,edition_no,1,actor,gen_random_uuid(),'Captura FG2',t);
    result:=jsonb_build_object('capture',event,'course',course);
  ELSIF st='FG3' THEN
    SELECT x.* INTO STRICT d FROM decision x JOIN course_state s USING(course_id)
      WHERE x.request_id=(q->>'approval')::uuid AND x.request_id=agreed(x.edition_id) AND s.url=url_in;
    -- Fecha y digest editorial no acreditan el contenido recibido en FG2.
    IF response=200 AND q->'matched'='true' AND NOT EXISTS(
      SELECT FROM revision v JOIN intake f USING(capture_id)
      WHERE v.course_id=d.course_id AND v.edition_id=d.edition_id AND v.revision_no=d.revision_no
        AND v.digest=d.digest AND f.source_id=src AND f.url=url_in AND f.raw_hash=observed)
    THEN RAISE EXCEPTION 'Captura distinta de la revisión acordada'; END IF;
    ok:=response=200 AND q->'matched'='true' AND q->'massFailure'='false'
      AND (q->>'date')::date=(SELECT starts FROM edition WHERE edition_id=d.edition_id)
      AND q->>'digest'=encode(d.digest,'hex');
    INSERT INTO observation(round_id,batch,item,attempt,purpose,actor,source_id,course_id,edition_id,revision_no,
        digest,url,observed_at,valid_until,status,matched,observed_date,observed_digest,mass_failure)
      VALUES(event,job,att,1,'monitor',actor,src,d.course_id,d.edition_id,d.revision_no,d.digest,url_in,t,
        least(deadline,d.valid_until),response,coalesce(ok,false),(q->>'date')::date,decode(q->>'digest','hex'),
        (q->>'massFailure')::boolean)
      RETURNING jsonb_build_object('round',round_id,'down',source_down,'incident',incident_at) INTO result;
  END IF;
  UPDATE flow_batch SET phase=CASE WHEN st='FG3' OR response=200 THEN 'done' ELSE 'failed' END WHERE batch=job;
  UPDATE flow_control SET paused=true,circuit_open=true WHERE station=st;
  RETURN coalesce(result,'{}')||jsonb_build_object('job',job,'status',response);
END $fn$;
REVOKE ALL ON FUNCTION pair_context(uuid),run_station(jsonb),approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamptz) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION pair_context(uuid),run_station(jsonb) TO sm_cert_flow;
GRANT EXECUTE ON FUNCTION approve_origin(uuid,uuid,uuid,bytea,text,bytea,timestamptz) TO sm_cert_approve;

-- El dueño de catálogo no lee firmas, membresías ni auditoría de acceso.
-- El segundo dueño comprueba el acuse concreto de 006 y la orden firmada de un solo uso.
GRANT USAGE,CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
GRANT SELECT ON decision TO sm_admin_reader;
CREATE POLICY cert_decision ON decision FOR SELECT TO sm_admin_reader USING(action='approve');
ALTER FUNCTION require_offer(uuid) SECURITY DEFINER;
ALTER FUNCTION require_offer(uuid) SET search_path=pg_catalog,catalogo_privado,pg_temp;
GRANT EXECUTE ON FUNCTION request_information(uuid,uuid,bigint,bigint,bytea,text,text,timestamptz),
  require_offer(uuid) TO sm_admin_reader;
-- La resolución firmada conserva la firma y ACL. Una sesión anterior a un
-- cambio de autoridad necesita un segundo factor posterior, aun si renueva el JWT.
SET LOCAL ROLE NONE;
GRANT USAGE, CREATE ON SCHEMA public TO sm_admin_reader;
SET LOCAL ROLE sm_admin_reader;
ALTER TABLE admin_privado.memberships DROP CONSTRAINT memberships_role_check,
 ADD CHECK(role IN ('admin','user')), ADD COLUMN generation uuid,
 ADD COLUMN changed_at timestamptz;
-- Separar el DEFAULT volátil de ADD COLUMN. La membresía de 006 conserva su
-- recibo físico y solo recibe nueva generación al cambiar de autoridad.
ALTER TABLE admin_privado.memberships ALTER COLUMN generation SET DEFAULT gen_random_uuid();
ALTER TABLE admin_privado.access_audit ADD COLUMN business_role text CHECK(business_role IN ('admin','user')),
 ADD COLUMN generation uuid;
  CREATE OR REPLACE FUNCTION public.admin_signed_rpc(p_rpc_name text, p_args jsonb, p_signed_payload text)
  RETURNS text LANGUAGE plpgsql VOLATILE SECURITY DEFINER
  SET search_path=pg_catalog, pg_temp
  AS $rpc$
  DECLARE
    claims jsonb;
    member admin_privado.memberships;
    headers jsonb;
    actor text;
    kid text;
    issued text;
    nonce_text text;
    sig text;
    payload_sig text;
    ref text;
    key_text text;
    starts timestamptz;
    ends timestamptz;
    deadline timestamptz;
    canonical text;
    expected bytea;
    supplied bytea;
    different int := 0;
  BEGIN
    -- PostgREST debe haber verificado el JWT y seleccionado el rol de la petición.
    IF session_user <> 'authenticator' OR current_setting('role') IS DISTINCT FROM 'authenticated'
       OR current_setting('request.method',true) IS DISTINCT FROM 'POST'
       OR p_rpc_name IS DISTINCT FROM 'admin_current_user_role'
       OR p_args IS DISTINCT FROM '{}'::jsonb OR p_signed_payload IS DISTINCT FROM '{}'
    THEN RETURN NULL; END IF;
    claims := nullif(current_setting('request.jwt.claims',true),'')::jsonb;
    headers := nullif(current_setting('request.headers',true),'')::jsonb;
    actor := headers->>'x-studiamatch-admin-rpc-actor';
    kid := headers->>'x-studiamatch-admin-rpc-key-id';
    issued := headers->>'x-studiamatch-admin-rpc-issued-at';
    nonce_text := headers->>'x-studiamatch-admin-rpc-nonce';
    sig := headers->>'x-studiamatch-admin-rpc-signature';
    payload_sig := headers->>'x-studiamatch-admin-rpc-payload-signature';
    IF (claims->>'role'='authenticated' AND claims->>'aal'='aal2'
        AND claims->>'sub'=actor AND actor ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        AND jsonb_typeof(claims->'exp')='number' AND claims->>'exp' ~ '^[0-9]{10}$'
        AND kid ~ '^[A-Za-z0-9._-]{1,32}$' AND issued ~ '^[0-9]{10}$'
        AND nonce_text ~ '^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$'
        AND sig ~ '^[a-f0-9]{64}$' AND payload_sig ~ '^[a-f0-9]{64}$'
        AND NOT (headers ? 'prefer')) IS NOT TRUE
    THEN RETURN NULL; END IF;
    deadline := least(to_timestamp(issued::bigint + 60),to_timestamp((claims->>'exp')::bigint));
    IF to_timestamp(issued::bigint) > clock_timestamp() OR clock_timestamp() >= deadline THEN RETURN NULL; END IF;

    SELECT k.project_ref,k.secret,k.created_at,k.valid_until INTO ref,key_text,starts,ends
    FROM admin_privado.signing_keys k
    WHERE k.key_id=kid AND k.created_at<=clock_timestamp() AND k.created_at < to_timestamp(issued::bigint + 1)
      AND k.valid_until > clock_timestamp()
      AND NOT EXISTS (SELECT FROM admin_privado.signing_keys x WHERE x.key_id<>kid
                      AND x.created_at<=clock_timestamp() AND x.valid_until>clock_timestamp());
    IF NOT FOUND OR claims->>'iss' IS DISTINCT FROM 'https://'||ref||'.supabase.co/auth/v1'
    THEN RETURN NULL; END IF;

    canonical := concat_ws(E'\n',actor,issued,nonce_text,kid);
    expected := admin_privado.hmac_sha256(convert_to(concat_ws(E'\n','studiamatch-admin-rpc-v1',
        ref,'POST','admin_signed_rpc',canonical),'UTF8'),convert_to(key_text,'UTF8'))
      || admin_privado.hmac_sha256(convert_to(concat_ws(E'\n','studiamatch-admin-rpc-payload-v1',
        ref,'POST','admin_signed_rpc',p_rpc_name,canonical,p_signed_payload),'UTF8'),
        convert_to(key_text,'UTF8'));
    supplied := decode(sig||payload_sig,'hex');
    FOR i IN 0..63 LOOP
      different := different | (get_byte(expected,i) # get_byte(supplied,i));
    END LOOP;
    IF different IS DISTINCT FROM 0 THEN RETURN NULL; END IF;
    -- Una baja y una resolución no pueden cruzarse. Nueva instantánea tras la espera.
    IF current_setting('transaction_isolation') <> 'read committed' THEN RETURN NULL; END IF;
    LOCK TABLE admin_privado.memberships IN SHARE MODE;
    deadline := least(deadline,ends);
    IF clock_timestamp() >= deadline THEN RETURN NULL; END IF;
    -- Incluso una petición firmada sin rol queda consumida, sin evento de acceso.
    DELETE FROM admin_privado.used_nonces WHERE expires_at<=clock_timestamp();
    INSERT INTO admin_privado.used_nonces(nonce,expires_at)
      VALUES (nonce_text::uuid,to_timestamp(issued::bigint + 60)) ON CONFLICT DO NOTHING;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO member FROM admin_privado.memberships m
       WHERE m.user_id=actor::uuid AND m.active AND m.account_status='ready'
       AND (m.changed_at IS NULL OR EXISTS(SELECT FROM jsonb_array_elements(claims->'amr') item
          WHERE item->>'method'='totp' AND item->>'timestamp' ~ '^[0-9]{10}$'
            AND to_timestamp((item->>'timestamp')::bigint) BETWEEN m.changed_at AND clock_timestamp()));
    IF FOUND
       AND EXISTS (SELECT FROM admin_privado.signing_keys k WHERE k.key_id=kid AND k.secret=key_text
                   AND k.project_ref=ref AND k.created_at=starts AND k.valid_until=ends
                   AND k.created_at<=clock_timestamp() AND k.valid_until>clock_timestamp())
       AND NOT EXISTS (SELECT FROM admin_privado.signing_keys x WHERE x.key_id<>kid
                       AND x.created_at<=clock_timestamp() AND x.valid_until>clock_timestamp())
       AND clock_timestamp()<deadline
    THEN
      INSERT INTO admin_privado.access_audit(event_id,event,subject_hash,request_hash,effective_until,business_role,generation)
      VALUES (gen_random_uuid(),'rol_admin',sha256(convert_to(actor,'UTF8')),
        sha256(convert_to(concat_ws(E'\n','studiamatch-admin-rpc-payload-v1',ref,'POST',
          'admin_signed_rpc',p_rpc_name,canonical,p_signed_payload),'UTF8')),deadline,member.role,member.generation);
      IF NOT FOUND OR clock_timestamp()>=deadline THEN RAISE EXCEPTION 'Acceso sin acuse vigente'; END IF;
      RETURN member.role;
    END IF;
    RETURN NULL;
  END
  $rpc$;
SET LOCAL ROLE NONE;
REVOKE USAGE, CREATE ON SCHEMA public FROM sm_admin_reader;
SET LOCAL ROLE sm_admin_reader;
-- Invitaciones y generación de autorización. La capacidad de envío y cotejo de
-- Auth no puede leer la cola editorial. El portal no recibe credenciales de Auth.
CREATE TABLE admin_privado.invitations(
 ticket uuid PRIMARY KEY, work_name text NOT NULL,
 authority bytea NOT NULL CHECK(octet_length(authority)=32),
 recipient bytea NOT NULL CHECK(octet_length(recipient)=32),
 granted text NOT NULL CHECK(granted IN ('admin','user')), issuer bytea CHECK(octet_length(issuer)=32),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), expires timestamptz NOT NULL,
 subject bytea CHECK(octet_length(subject)=32),
 phase text NOT NULL DEFAULT 'reserved' CHECK(phase IN ('reserved','sending','sent','cancelled','used')),
 CHECK(isfinite(expires) AND expires>created_at AND expires<=created_at+interval '24 hours'),
 CHECK(phase NOT IN ('sent','used') OR subject IS NOT NULL),
 CHECK(issuer IS NOT NULL OR granted='admin')
);
CREATE UNIQUE INDEX only_first ON admin_privado.invitations((true)) WHERE issuer IS NULL;
CREATE UNIQUE INDEX outstanding ON admin_privado.invitations(recipient) WHERE phase IN ('reserved','sending','sent');
ALTER TABLE admin_privado.invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE admin_privado.invitations FORCE ROW LEVEL SECURITY;
REVOKE ALL ON admin_privado.invitations FROM PUBLIC,anon,authenticated,service_role;
CREATE POLICY invitations_read ON admin_privado.invitations FOR SELECT TO sm_admin_reader USING(true);
CREATE POLICY invitations_new ON admin_privado.invitations FOR INSERT TO sm_admin_reader WITH CHECK(phase='reserved');
CREATE POLICY invitations_move ON admin_privado.invitations FOR UPDATE TO sm_admin_reader
 USING(phase IN ('reserved','sending','sent')) WITH CHECK(phase IN ('cancelled','sending','sent','used'));
ALTER TABLE admin_privado.access_audit DROP CONSTRAINT access_audit_event_check,
 ADD CHECK(event IN ('alta','suspension','retirada','baja_auth','rol_admin','portal')),
 ADD COLUMN detail jsonb;
CREATE POLICY portal_write ON admin_privado.access_audit FOR INSERT TO sm_admin_reader
 WITH CHECK(event='portal' AND detail IS NOT NULL);
CREATE POLICY portal_read ON admin_privado.access_audit FOR SELECT TO sm_admin_reader USING(event IN ('portal','alta'));
CREATE POLICY invited ON admin_privado.memberships FOR INSERT TO sm_admin_reader
 WITH CHECK(active AND account_status='ready' AND EXISTS(SELECT FROM admin_privado.invitations i
  WHERE i.subject=sha256(convert_to(user_id::text,'UTF8')) AND i.granted=role AND i.phase='sent' AND i.expires>clock_timestamp()));
CREATE POLICY changed ON admin_privado.memberships FOR UPDATE TO sm_admin_reader
 USING(user_id::text=current_setting('sm.account_change',true))
 WITH CHECK(user_id::text=current_setting('sm.account_change',true) AND account_status='ready' AND changed_at IS NOT NULL);

-- El nombre de trabajo lo elige el emisor. Ningún metadato del invitado
-- ni dato de contacto participa en la referencia editorial.
CREATE FUNCTION catalogo_privado.work_label(label text, ticket uuid) RETURNS text
 LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $fn$
BEGIN
 IF (length(label) BETWEEN 3 AND 48 AND label=btrim(label)
    AND label ~ '^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+([ .-][A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)*$'
    AND ticket IS NOT NULL) IS NOT TRUE THEN RAISE EXCEPTION 'Nombre de trabajo inválido'; END IF;
 RETURN label||' · SM-'||left(encode(sha256(convert_to(ticket::text,'UTF8')),'hex'),10);
END $fn$;
ALTER TABLE admin_privado.invitations ADD CHECK(catalogo_privado.work_label(work_name,ticket) IS NOT NULL);
CREATE FUNCTION catalogo_privado.member_label(subject bytea) RETURNS text
 LANGUAGE sql STABLE STRICT SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
 SELECT detail->>'alias' FROM access_audit
 WHERE event='portal' AND subject_hash=subject AND detail->>'action' IN ('identify','complete')
$fn$;
CREATE UNIQUE INDEX one_work_identity ON admin_privado.access_audit(subject_hash)
 WHERE event='portal' AND detail->>'action' IN ('identify','complete');
REVOKE ALL ON FUNCTION work_label(text,uuid),member_label(bytea) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION member_label(bytea) TO sm_catalog_owner;

CREATE FUNCTION catalogo_privado.accounts(action text, data jsonb, actor bytea) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
DECLARE
 m memberships; next_role text; enabled boolean; target bytea; invitation invitations;
 event uuid:=gen_random_uuid(); summary jsonb; reason text:=data->>'reason';
BEGIN
 LOCK TABLE memberships IN SHARE ROW EXCLUSIVE MODE;
 IF NOT EXISTS(SELECT FROM memberships WHERE sha256(convert_to(user_id::text,'UTF8'))=actor
     AND active AND role='admin' AND account_status='ready') THEN RAISE EXCEPTION 'Sin permiso'; END IF;
 IF action='overview' THEN
   RETURN jsonb_build_object(
     'members',(SELECT coalesce(jsonb_agg(jsonb_build_object('alias',catalogo_privado.member_label(sha256(convert_to(user_id::text,'UTF8'))),'version',coalesce(generation,left(encode(sha256(convert_to('sm-generation:'||user_id::text,'UTF8')),'hex'),32)::uuid),'active',active,'role',role,
       'own',sha256(convert_to(user_id::text,'UTF8'))=actor) ORDER BY user_id),'[]') FROM memberships),
     'pending',(SELECT coalesce(jsonb_agg(jsonb_build_object('alias',catalogo_privado.work_label(work_name,ticket),
       'ticket',ticket,'role',granted,'state',phase,'expires',expires)),'[]') FROM invitations WHERE phase IN ('reserved','sending','sent')),
     'audit',(SELECT coalesce(jsonb_agg(x),'[]') FROM (SELECT recorded_at,detail->>'action' action,
       detail->>'alias' subject,detail->>'operator' principal FROM access_audit
       WHERE access_audit.event='portal' ORDER BY recorded_at DESC LIMIT 20) x));
 END IF;
 IF position('@' in reason)>0 OR coalesce(length(btrim(reason)),0) NOT BETWEEN 8 AND 1000 OR reason !~ '[^[:space:]]'
 THEN RAISE EXCEPTION 'Falta motivo'; END IF;
 IF action='setting' THEN
   summary:=jsonb_build_object('setting',data->>'name','station',data->>'station');
   target:=actor;
 ELSIF action='invite' THEN
   target:=decode(data->>'recipient','hex');
   INSERT INTO invitations(ticket,work_name,authority,recipient,granted,issuer,expires)
     VALUES(event,data->>'workName',decode(data->>'authority','hex'),target,data->>'role',actor,to_timestamp((data->>'expires')::bigint)) RETURNING * INTO invitation;
   summary:=jsonb_build_object('role',invitation.granted);
 ELSIF action='cancel' THEN
   UPDATE invitations SET phase='cancelled' WHERE ticket=(data->>'ticket')::uuid
     AND phase IN ('reserved','sending','sent') AND issuer IS NOT NULL RETURNING * INTO STRICT invitation;
   target:=invitation.recipient;
   summary:=jsonb_build_object('ticket',invitation.ticket);
 ELSIF action IN ('suspend','resume','promote','demote') THEN
   SELECT * INTO STRICT m FROM memberships WHERE coalesce(generation,left(encode(sha256(convert_to('sm-generation:'||user_id::text,'UTF8')),'hex'),32)::uuid)=(data->>'version')::uuid AND account_status='ready';
   target:=sha256(convert_to(m.user_id::text,'UTF8'));
   IF actor=target OR (action='resume')=m.active
     OR (action='promote' AND m.role<>'user') OR (action='demote' AND m.role<>'admin')
     OR (m.role='admin' AND action IN ('demote','suspend') AND NOT EXISTS(SELECT FROM memberships
       WHERE active AND role='admin' AND account_status='ready' AND user_id<>m.user_id))
   THEN RAISE EXCEPTION 'Cambio incompatible'; END IF;
   next_role:=CASE action WHEN 'promote' THEN 'admin' WHEN 'demote' THEN 'user' ELSE m.role END;
   enabled:=action<>'suspend';
   PERFORM set_config('sm.account_change',m.user_id::text,true);
   UPDATE memberships SET active=enabled,role=next_role,generation=gen_random_uuid(),changed_at=clock_timestamp()
     WHERE user_id=m.user_id AND generation IS NOT DISTINCT FROM m.generation;
   IF NOT FOUND THEN RAISE EXCEPTION 'Cambio no confirmado'; END IF;
   PERFORM set_config('sm.account_change','',true);
   summary:=jsonb_build_object('before',jsonb_build_array(m.active,m.role),'after',jsonb_build_array(enabled,next_role));
 ELSE RAISE EXCEPTION 'Acción desconocida';
 END IF;
 INSERT INTO access_audit(event_id,event,subject_hash,detail)
   VALUES(event,'portal',target,summary||jsonb_build_object('action',action,'operator',catalogo_privado.member_label(actor),
      'alias',CASE WHEN invitation.ticket IS NOT NULL THEN catalogo_privado.work_label(invitation.work_name,invitation.ticket)
                   ELSE catalogo_privado.member_label(target) END,'reason',reason));
 RETURN jsonb_build_object('committed',true,'event',event);
END $fn$;
REVOKE ALL ON FUNCTION accounts(text,jsonb,bytea) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION accounts(text,jsonb,bytea) TO sm_catalog_owner;

-- El puerto de alta contrasta Auth por canal privado antes del acuse. No recibe
-- un rol en confirmación. La reserva inicial es exclusiva del custodio.
CREATE FUNCTION catalogo_privado.enrol(action text,data jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
DECLARE
 i invitations; address bytea:=decode(data->>'recipient','hex');
 uid uuid:=(data->>'subject')::uuid; subject_hash bytea:=sha256(convert_to(uid::text,'UTF8'));
BEGIN
 LOCK TABLE memberships IN SHARE ROW EXCLUSIVE MODE;
 LOCK TABLE invitations IN SHARE ROW EXCLUSIVE MODE;
 IF action='identify' THEN
   -- Transición única del titular ya acreditado en 006. No crea ni modifica membresías.
   IF session_user<>'postgres' OR NOT EXISTS(SELECT FROM memberships WHERE user_id=uid AND active
      AND role='admin' AND account_status='ready' AND generation IS NULL)
      OR EXISTS(SELECT FROM invitations) OR (SELECT count(*) FROM memberships)<>1
      OR EXISTS(SELECT FROM access_audit WHERE event='portal')
   THEN RAISE EXCEPTION 'Titular anterior no acreditado'; END IF;
   i.ticket:=gen_random_uuid();
   i.work_name:=data->>'workName';
 ELSIF action='first' THEN
   IF session_user<>'postgres' OR EXISTS(SELECT FROM memberships) OR EXISTS(SELECT FROM access_audit WHERE event IN ('portal','alta'))
     OR data->>'owner' IS DISTINCT FROM data->>'recipient'
   THEN RAISE EXCEPTION 'Primera reserva cerrada'; END IF;
   INSERT INTO invitations(ticket,work_name,authority,recipient,granted,expires)
     VALUES(gen_random_uuid(),data->>'workName',decode(data->>'authority','hex'),address,'admin',to_timestamp((data->>'expires')::bigint)) RETURNING * INTO STRICT i;
 ELSIF action='claim' THEN
   UPDATE invitations SET phase='sending' WHERE ticket=(data->>'ticket')::uuid AND recipient=address
     AND authority=decode(data->>'authority','hex') AND expires>clock_timestamp() AND phase='reserved'
     AND expires<=to_timestamp((data->>'expires')::bigint) RETURNING * INTO STRICT i;
 ELSIF action='sent' THEN
   UPDATE invitations SET phase='sent',subject=subject_hash WHERE ticket=(data->>'ticket')::uuid
     AND recipient=address AND authority=decode(data->>'authority','hex') AND expires>clock_timestamp() AND phase='sending' RETURNING * INTO STRICT i;
 ELSIF action='complete' THEN
   IF (data->>'aal'='aal2' AND data->>'method'='totp' AND data->'confirmed'='true'
       AND to_timestamp((data->>'verified')::bigint) BETWEEN clock_timestamp()-interval '5 minutes' AND clock_timestamp()
       AND NOT data?'role') IS NOT TRUE THEN RAISE EXCEPTION 'Falta verificación'; END IF;
   SELECT * INTO STRICT i FROM invitations x WHERE x.recipient=address AND x.subject=subject_hash
     AND x.phase='sent' AND x.authority=decode(data->>'authority','hex') AND x.expires>clock_timestamp() AND x.created_at<=to_timestamp((data->>'verified')::bigint)+interval '1 second';
   IF (i.issuer IS NULL AND EXISTS(SELECT FROM memberships)) OR (i.issuer IS NOT NULL AND NOT EXISTS(
     SELECT FROM memberships WHERE active AND role='admin' AND account_status='ready' AND
       sha256(convert_to(user_id::text,'UTF8'))=i.issuer)) THEN RAISE EXCEPTION 'Emisor sin autorización'; END IF;
   INSERT INTO memberships(user_id,active,account_status,role,changed_at) VALUES(uid,true,'ready',i.granted,clock_timestamp());
   UPDATE invitations SET phase='used' WHERE ticket=i.ticket AND expires>clock_timestamp();
   IF NOT FOUND THEN RAISE EXCEPTION 'Invitación vencida'; END IF;
 ELSE RAISE EXCEPTION 'Acción desconocida';
 END IF;
 INSERT INTO access_audit(event_id,event,subject_hash,detail)
   VALUES(gen_random_uuid(),'portal',coalesce(subject_hash,address),jsonb_build_object('action',action,'ticket',i.ticket,
     'role',i.granted,'alias',catalogo_privado.work_label(i.work_name,i.ticket),
     'operator',coalesce(catalogo_privado.member_label(i.issuer),'Custodio')));
 RETURN i.ticket;
END $fn$;
REVOKE ALL ON FUNCTION enrol(text,jsonb) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION enrol(text,jsonb) TO sm_cert_enrol;

CREATE POLICY cert_audit ON admin_privado.access_audit FOR SELECT TO sm_admin_reader USING(event='rol_admin');
CREATE POLICY cert_queue ON admin_privado.information_requests FOR SELECT TO sm_admin_reader USING(true);
CREATE POLICY cert_hold ON admin_privado.information_requests FOR UPDATE TO sm_admin_reader USING(true) WITH CHECK(false);
CREATE POLICY cert_request ON admin_privado.information_requests FOR INSERT TO sm_admin_reader WITH CHECK(attention='pending');
CREATE POLICY cert_mail ON admin_privado.notification_outbox FOR SELECT TO sm_admin_reader USING(true);
CREATE POLICY cert_enqueue ON admin_privado.notification_outbox FOR INSERT TO sm_admin_reader WITH CHECK(delivery='queued');
CREATE POLICY cert_ack ON admin_privado.notification_outbox FOR UPDATE TO sm_admin_reader USING(delivery IN ('queued','sending')) WITH CHECK(delivery IN ('sending','uncertain','accepted'));
CREATE FUNCTION catalogo_privado.check_panel(body text,signature text) RETURNS jsonb LANGUAGE plpgsql
  SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
DECLARE
  q jsonb:=body::jsonb; business text; expected bytea; supplied bytea; diff int:=0; deadline timestamptz;
BEGIN
  IF (body IS JSON OBJECT WITH UNIQUE KEYS AND octet_length(body)<=65536 AND signature ~ '^[0-9a-f]{64}$'
     AND q->>'project'='qulwlgpjoqkkwzinqsjh' AND q->>'roleProof' ~ '^[0-9a-f]{64}$'
     AND current_setting('transaction_isolation')='read committed') IS NOT TRUE
  THEN RAISE EXCEPTION 'Orden inválida'; END IF;
  IF q->>'operation' IN ('manage','settings') THEN LOCK TABLE memberships IN SHARE ROW EXCLUSIVE MODE;
  ELSE LOCK TABLE memberships IN SHARE MODE; END IF;
  LOCK TABLE signing_keys IN SHARE MODE;
  SELECT hmac_sha256(convert_to('studiamatch-panel-v1'||chr(10)||body,'UTF8'),convert_to(k.secret,'UTF8')),
         least(a.effective_until,k.valid_until),m.role
    INTO STRICT expected,deadline,business
    FROM signing_keys k,access_audit a,memberships m
    WHERE m.active AND m.role=a.business_role AND m.generation IS NOT DISTINCT FROM a.generation AND m.account_status='ready' AND m.user_id::text=q->>'actor'
      AND a.event='rol_admin' AND a.subject_hash=sha256(convert_to(m.user_id::text,'UTF8'))
      AND a.request_hash=decode(q->>'roleProof','hex') AND a.effective_until>clock_timestamp()
      AND k.key_id=q->>'keyId' AND k.project_ref=q->>'project' AND k.created_at<=a.recorded_at
      AND k.valid_until>clock_timestamp() AND NOT EXISTS(SELECT FROM signing_keys x
        WHERE x.key_id<>k.key_id AND x.created_at<=clock_timestamp() AND x.valid_until>clock_timestamp());
  supplied:=decode(signature,'hex');
  FOR i IN 0..31 LOOP
    diff:=diff | (get_byte(expected,i) # get_byte(supplied,i));
  END LOOP;
  IF diff IS DISTINCT FROM 0 OR clock_timestamp()>=deadline THEN RAISE EXCEPTION 'Orden no acreditada'; END IF;
  INSERT INTO used_nonces VALUES((q->>'id')::uuid,deadline);
  RETURN jsonb_build_object('until',deadline,'role',business);
END $fn$;
CREATE FUNCTION catalogo_privado.pending_contacts() RETURNS TABLE(approval uuid,email text)
  LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
    SELECT decision_id,contact_email FROM information_requests WHERE attention='pending'
      ORDER BY received_at,request_id LIMIT 20
  $fn$;
REVOKE ALL ON FUNCTION check_panel(text,text),pending_contacts() FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION check_panel(text,text),pending_contacts() TO sm_catalog_owner;
CREATE FUNCTION catalogo_privado.contact(action text,p jsonb) RETURNS jsonb
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,catalogo_privado,pg_temp AS $fn$
DECLARE result jsonb;
BEGIN
  PERFORM pg_advisory_xact_lock_shared(28031406);
  IF action='record' THEN
    IF p->>'consent' IS DISTINCT FROM 'informacion-v1' THEN RAISE EXCEPTION 'Falta consentimiento'; END IF;
    SELECT to_jsonb(request_information((p->>'id')::uuid,d.request_id,d.edition_id,d.revision_no,d.digest,
       p->>'email',p->>'consent',least(to_timestamp((p->>'deadline')::bigint/1000.0),clock_timestamp()+interval '24h')))
      INTO STRICT result FROM decision d WHERE d.request_id=(p->>'approval')::uuid
        AND d.course_id=(p->>'course')::uuid AND d.edition_id=(p->>'edition')::bigint AND d.action='approve'
        AND d.round_id=(p->>'round')::uuid AND d.revision_no=(p->>'revision')::bigint
        AND d.digest=decode(p->>'digest','hex') AND p->>'deadline' ~ '^[0-9]{13}$';
  ELSIF action='claim' THEN
    UPDATE notification_outbox o SET delivery='sending',attempt_id=(p->>'attempt')::uuid,
      attempt_until=least(r.send_by,r.received_at+interval '24 hours',clock_timestamp()+interval '20 seconds')
    FROM information_requests r WHERE o.request_id=r.request_id AND o.request_id=(p->>'id')::uuid
      AND o.audience=p->>'audience' AND delivery='queued' AND r.attention<>'closed'
      AND clock_timestamp()<least(r.send_by,r.received_at+interval '24 hours')
    RETURNING jsonb_build_object('id',o.request_id,'audience',o.audience,'attempt',o.attempt_id,
      'received',floor(extract(epoch FROM r.received_at)*1000),'until',floor(extract(epoch FROM o.attempt_until)*1000),
      'email',CASE WHEN o.audience='requester' THEN r.contact_email END) INTO result;
  ELSIF action='finish' THEN
    UPDATE notification_outbox SET delivery=p->>'delivery',ack_hash=decode(p->>'ack','hex')
      WHERE request_id=(p->>'id')::uuid AND audience=p->>'audience' AND delivery='sending'
        AND attempt_id=(p->>'attempt')::uuid AND p->>'delivery' IN ('accepted','uncertain')
      RETURNING to_jsonb(delivery) INTO STRICT result;
  ELSE RAISE EXCEPTION 'Operación de contacto desconocida';
  END IF;
  RETURN result;
END $fn$;
REVOKE ALL ON FUNCTION contact(text,jsonb) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION contact(text,jsonb) TO sm_cert_site;
SET LOCAL ROLE sm_catalog_owner;
REVOKE CREATE ON SCHEMA catalogo_privado FROM sm_admin_reader;

-- Una edición documentada por ficha en esta primera integración. La selección nunca se toma del navegador.
ALTER TABLE editorial_log ADD COLUMN actor_role text CHECK(actor_role IN ('admin','user','FG2','FG3'));
-- Una sola fila de bitácora por acción. La atribución se materializa en la
-- transacción, nunca desde el rol actual del autor al consultar el historial.
CREATE FUNCTION catalogo_privado.attribute_change() RETURNS trigger LANGUAGE plpgsql
 SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
BEGIN
 IF NEW.action='source_down' THEN NEW.actor_role:='FG3';
 ELSIF NEW.action='draft' AND NEW.after_data->>'revision_no'='1'
    OR NEW.action='state' AND NEW.before_data IS NULL THEN NEW.actor_role:='FG2';
 ELSE
   NEW.actor_role:=nullif(current_setting('sm.panel_role',true),'');
   IF NEW.actor_role IS NULL OR NEW.actor_role NOT IN ('admin','user')
      OR current_setting('sm.panel_actor',true) IS DISTINCT FROM encode(NEW.actor,'hex')
   THEN RAISE EXCEPTION 'Falta autoría'; END IF;
 END IF;
 RETURN NEW;
END $fn$;
REVOKE ALL ON FUNCTION attribute_change() FROM PUBLIC,anon,authenticated,service_role;
CREATE TRIGGER attribute_change BEFORE INSERT ON editorial_log FOR EACH ROW EXECUTE FUNCTION attribute_change();

CREATE FUNCTION catalogo_privado.revision_changes(eid bigint, upto bigint, fields text[]) RETURNS jsonb
 LANGUAGE sql SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
 WITH latest AS (SELECT coalesce(max(revision_no),0) n FROM decision WHERE edition_id=eid AND action='approve'),
 history AS (
   SELECT r.revision_no,r.snapshot,lag(r.snapshot) OVER (ORDER BY r.revision_no) AS previous,
     l.actor_role,l.recorded_at,l.actor
   FROM revision r JOIN editorial_log l USING(request_id,edition_id,course_id,actor)
   WHERE r.edition_id=eid AND r.revision_no<=upto AND l.action='draft'
 )
 SELECT coalesce(jsonb_agg(jsonb_build_object('field',key,'before',previous->key,'after',snapshot->key,
    'author',CASE WHEN actor_role='FG2' THEN 'Harvester' ELSE member_label(actor) END,
    'role',actor_role,'at',recorded_at,'revision',revision_no,'recent',revision_no>latest.n)
    ORDER BY revision_no,ord),'[]')
 FROM history,latest,unnest(fields) WITH ORDINALITY f(key,ord)
 WHERE coalesce(previous->key,'null'::jsonb) IS DISTINCT FROM coalesce(snapshot->key,'null'::jsonb)
 $fn$;
REVOKE ALL ON FUNCTION revision_changes(bigint,bigint,text[]) FROM PUBLIC,anon,authenticated,service_role;
CREATE FUNCTION catalogo_privado.panel_command(body text,signature text) RETURNS jsonb
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
DECLARE
  proof jsonb:=check_panel(body,signature);
  deadline timestamptz:=(proof->>'until')::timestamptz;
  business text:=proof->>'role';
  q jsonb:=body::jsonb; op text:=q->>'operation'; args jsonb:=q->'args';
  who bytea:=sha256(convert_to(q->>'actor','UTF8')); request uuid:=(q->>'id')::uuid;
  cid uuid:=coalesce(args->>'p_course_id',args->>'course',args#>>'{confirm,course}')::uuid;
  s course_state; e edition; v revision; f intake; d decision; o observation;
  ref jsonb; result jsonb; reason text; patch jsonb; changes jsonb; prev uuid;
  fields text[]:=ARRAY['name','price_pen','price_status','mode','duration','description_long','syllabus',
     'target_audience','requirements','certification','benefits','objectives','start_date_text'];
BEGIN
  PERFORM pg_advisory_xact_lock_shared(28031406);
  IF business IS DISTINCT FROM 'admin' AND (business='user' AND
     (op IN ('identity','admin_get_course_queue_facets','admin_count_course_queue_filtered','admin_get_course_queue_filtered',
       'admin_get_course_editorial','admin_update_course','admin_get_course_audit')
       OR (op='decision' AND coalesce(args#>>'{confirm,action}',args->>'inspect')='publish'
           AND NOT(args?'confirm' AND args?'inspect')))) IS NOT TRUE
  THEN RAISE EXCEPTION 'Operación fuera de rol'; END IF;
  IF position('@' in coalesce(args->>'reason',''))>0 OR position('@' in coalesce(args->>'p_reason',''))>0
    THEN RAISE EXCEPTION 'Motivo con datos de contacto'; END IF;
  PERFORM set_config('sm.panel_role',business,true);
  PERFORM set_config('sm.panel_actor',encode(who,'hex'),true);
  IF member_label(who) IS NULL THEN RAISE EXCEPTION 'Falta identidad de trabajo'; END IF;
  IF op='identity' THEN
    result:=jsonb_build_object('alias',member_label(who));
  ELSIF op='settings' THEN
    reason:=args->>'reason';
    IF (args->>'station' IN ('FG1','FG2','FG3') AND length(btrim(reason)) BETWEEN 8 AND 1000 AND reason ~ '[^[:space:]]'
      AND args->>'action' IN ('schedule','engine')) IS NOT TRUE THEN RAISE EXCEPTION 'Configuración inválida'; END IF;
    PERFORM pg_advisory_xact_lock(28031407);
    INSERT INTO flow_control(station,paused,circuit_open,max_attempts,budget) VALUES(args->>'station',true,true,1,1)
      ON CONFLICT(station) DO NOTHING;
    IF args->>'action'='schedule' THEN
      IF (jsonb_typeof(args->'paused')='boolean' AND (args->'minute'='null' OR
          (args->>'minute' ~ '^[0-9]{1,4}$' AND (args->>'minute')::int BETWEEN 0 AND 1439))) IS NOT TRUE
      THEN RAISE EXCEPTION 'Horario inválido'; END IF;
      UPDATE flow_control SET maintenance=(args->>'paused')::boolean,local_minute=(args->>'minute')::int,
        configured_at=clock_timestamp() WHERE station=args->>'station';
    ELSE
      patch:=args->'sealed';
      IF (args->>'station'='FG2' AND patch-ARRAY['provider','model','iv','tag','cipher']='{}'
        AND patch->>'provider' ~ '^[a-z0-9_-]{1,40}$' AND patch->>'model' ~ '^[a-zA-Z0-9_.:-]{1,100}$'
        AND patch->>'iv' ~ '^[a-f0-9]{24}$' AND patch->>'tag' ~ '^[a-f0-9]{32}$'
        AND length(patch->>'cipher') BETWEEN 16 AND 4096 AND patch->>'cipher' ~ '^[a-f0-9]+$') IS NOT TRUE THEN RAISE EXCEPTION 'Proveedor inválido'; END IF;
      UPDATE flow_control SET engine=patch,configured_at=clock_timestamp() WHERE station='FG2';
    END IF;
    result:=accounts('setting',jsonb_build_object('name',args->>'action','station',args->>'station','reason',reason),who);
  ELSIF op='manage' THEN
    result:=accounts(args->>'action',args,who);
    IF args->>'action'='overview' THEN result:=result||jsonb_build_object('flows',schedule_status()); END IF;
  ELSIF op='contacts' THEN
    SELECT coalesce(jsonb_agg(jsonb_build_object('email',p.email,'course',r.snapshot->>'name')),'[]') INTO result
      FROM pending_contacts() p JOIN decision x ON x.request_id=p.approval JOIN revision r USING(edition_id,revision_no);
  ELSIF op IN ('admin_get_course_queue_facets','admin_count_course_queue_filtered','admin_get_course_queue_filtered') THEN
    WITH queue AS (
      SELECT a.course_id,coalesce(a.manual->>'name',c.name) course_name,i.name institution_name,i.slug institution_slug,
       a.quality quality_status,CASE WHEN EXISTS(SELECT FROM decision x WHERE x.course_id=a.course_id
         AND x.action='approve' AND NOT EXISTS(SELECT FROM decision z WHERE z.edition_id=x.edition_id AND z.action='withdraw'))
         THEN 'published' WHEN a.manual='{}' THEN 'pending_review' ELSE 'draft' END editorial_status,
       (SELECT max(l.recorded_at) FROM editorial_log l WHERE l.course_id=a.course_id) updated_at
      FROM course_state a JOIN courses c ON c.id=a.course_id JOIN institutions i ON i.id=a.institution_id
      WHERE i.is_active AND a.active AND NOT a.archived
    ), filtered AS (
      SELECT * FROM queue WHERE coalesce(args->>'p_editorial_status',editorial_status)=editorial_status
        AND coalesce(args->>'p_quality_status',quality_status)=quality_status
        AND coalesce(args->>'p_institution_slug',institution_slug)=institution_slug
    ), page AS (
      SELECT * FROM filtered WHERE args->>'p_after_cursor' IS NULL OR (updated_at,course_id)<
       ((((args->>'p_after_cursor')::jsonb)->>'updated_at')::timestamptz,(((args->>'p_after_cursor')::jsonb)->>'id')::uuid)
      ORDER BY updated_at DESC,course_id DESC LIMIT 21
    )
    SELECT CASE op WHEN 'admin_get_course_queue_facets' THEN jsonb_build_object(
      'institutions',(SELECT coalesce(jsonb_agg(jsonb_build_object('name',name,'slug',slug) ORDER BY slug),'[]') FROM institutions WHERE is_active),
      'editorial_counts',jsonb_build_object('pending_review',count(*) FILTER(WHERE editorial_status='pending_review'),
        'draft',count(*) FILTER(WHERE editorial_status='draft'),'published',count(*) FILTER(WHERE editorial_status='published'),'archived',0),
      'quality_counts',jsonb_build_object('pending',count(*) FILTER(WHERE quality_status='pending'),
        'complete',count(*) FILTER(WHERE quality_status='complete'),'blocked',count(*) FILTER(WHERE quality_status='blocked')))
      WHEN 'admin_count_course_queue_filtered' THEN jsonb_build_object('total',count(*))
      ELSE (SELECT coalesce(jsonb_agg(p ORDER BY updated_at DESC,course_id DESC),'[]') FROM page p) END
      INTO result FROM filtered;
  ELSIF op='admin_get_course_audit' THEN
    SELECT coalesce(jsonb_agg(z ORDER BY created_at DESC,id DESC),'[]') INTO result FROM (
      SELECT l.request_id id,l.recorded_at created_at,l.action,
        CASE WHEN args->>'p_first'='1' AND l.action='draft' AND l.actor=who THEN l.reason END reason,
        CASE WHEN args->>'p_first'='1' AND l.action='draft' AND l.actor=who THEN l.after_data->'snapshot' END values,
        CASE WHEN args->>'p_first'='1' AND l.action='draft' AND l.actor=who THEN prior.snapshot END previous,
        l.after_data->'state_version' version
      FROM editorial_log l LEFT JOIN revision prior ON prior.edition_id=l.edition_id
        AND prior.revision_no=(l.after_data->>'revision_no')::bigint-1
      WHERE l.course_id=cid AND l.action<>'state' AND (args->>'p_after_id' IS NULL OR
         (l.recorded_at,l.request_id)<((args->>'p_after_created_at')::timestamptz,(args->>'p_after_id')::uuid))
      ORDER BY l.recorded_at DESC,l.request_id DESC LIMIT 21) z;
  ELSE
    SELECT * INTO STRICT s FROM course_state WHERE course_id=cid AND active FOR UPDATE;
    SELECT * INTO STRICT e FROM edition WHERE course_id=cid;
    SELECT * INTO STRICT f FROM intake WHERE capture_id=s.capture_id;
    IF NOT source_valid(f.source_id,s.institution_id,s.url,clock_timestamp()) THEN RAISE EXCEPTION 'Fuente ausente'; END IF;
    SELECT * INTO STRICT v FROM revision WHERE edition_id=e.edition_id ORDER BY revision_no DESC LIMIT 1;
    SELECT * INTO d FROM decision WHERE edition_id=e.edition_id ORDER BY decided_at DESC,action DESC LIMIT 1;
    IF s.archived THEN RAISE EXCEPTION 'Curso archivado'; END IF;
    IF op='quality' THEN
      reason:=args->>'reason';
      IF (business='admin' AND length(btrim(reason)) BETWEEN 8 AND 1000 AND reason ~ '[^[:space:]]'
         AND s.version=(args->>'version')::bigint AND args->>'value' IN ('pending','complete','blocked','archive')
         AND s.quality<>args->>'value' AND (d.action IS DISTINCT FROM 'approve' OR args->>'value'='complete'))
         IS NOT TRUE THEN RAISE EXCEPTION 'Cambio de calidad rechazado'; END IF;
      UPDATE course_state SET version=version+1,request_id=request,actor=who,reason=args->>'reason',
        archived=args->>'value'='archive',quality=CASE WHEN args->>'value'='archive' THEN 'blocked' ELSE args->>'value' END
        WHERE course_id=cid;
      IF args->>'value'='complete' AND s.manual<>'{}' AND d.action IS DISTINCT FROM 'withdraw' THEN
        -- Reacreditar el borrador sin cambiar la autoría de los campos.
        INSERT INTO revision(course_id,edition_id,revision_no,actor,reason,request_id)
          VALUES(cid,e.edition_id,v.revision_no+1,who,reason,gen_random_uuid());
      END IF;
      result:=jsonb_build_object('committed',true,'event',request);
    ELSIF op='admin_get_course_editorial' THEN
      result:=jsonb_build_object('course_id',cid,'version',s.version,'institution_name',v.snapshot->>'institution_name',
        'editorial_status',CASE WHEN d.action='approve' THEN 'published' WHEN s.manual='{}' THEN 'pending_review' ELSE 'draft' END,
        'source',CASE WHEN f.url=s.url AND f.url=v.snapshot->>'url' AND f.capture_id=v.capture_id
         AND EXISTS(SELECT FROM stage_result z WHERE z.capture_id=f.capture_id AND z.stage='classified'
          AND z.version=v.stage_version AND z.done AND z.verified AND z.field_sources->>'origin'=f.url
          AND z.field_sources->>'raw'=encode(f.raw_hash,'hex')) THEN f.url END,
        'revision',v.revision_no,'edition',e.edition_id::text,'proof',encode(v.digest,'hex'),
        'changes',revision_changes(e.edition_id,v.revision_no,fields),
        'last_decision',CASE WHEN d.request_id IS NOT NULL THEN (SELECT jsonb_build_object(
          'author',member_label(l.actor),'role',l.actor_role,'at',l.recorded_at,
          'revision',d.revision_no,'reason',l.reason,'action',d.action)
          FROM editorial_log l WHERE l.request_id=d.request_id) END,
        'has_unpublished_changes',d.revision_no IS DISTINCT FROM v.revision_no,'current_values',v.snapshot);
    ELSIF op='admin_update_course' THEN
      reason:=args->>'p_reason'; patch:=args->'p_manual_overrides';
      IF (length(regexp_replace(reason,'^[[:space:]]+|[[:space:]]+$','','g')) BETWEEN 8 AND 1000 AND jsonb_typeof(patch)='object' AND patch<>'{}' AND patch-fields='{}'
          AND NOT EXISTS(SELECT FROM jsonb_each(patch) x WHERE jsonb_typeof(x.value)<>'string'
            OR length(btrim(x.value#>>'{}')) NOT BETWEEN 1 AND 1000)
          AND (NOT patch?'price_pen' OR patch->>'price_pen' ~ '^[0-9]{1,10}([.][0-9]{1,2})?$')) IS NOT TRUE
      THEN RAISE EXCEPTION 'Edición inválida'; END IF;
      -- Un cambio de calidad solo avanza la versión de trabajo. La siguiente
      -- edición debe partir de la misma captura, etapa y contenido manual.
      IF s.version IS DISTINCT FROM (args->>'p_version')::bigint OR d.action='withdraw'
         OR v.capture_id<>s.capture_id OR v.stage_version<>s.stage_version OR NOT v.snapshot @> s.manual THEN
        result:=jsonb_build_object('course_id',cid,'success',false,'error','Optimistic lock failed: version mismatch');
      ELSE
        changes:=CASE WHEN patch?'price_pen' THEN jsonb_set(patch,'{price_pen}',to_jsonb((patch->>'price_pen')::numeric)) ELSE patch END;
        IF NOT EXISTS(SELECT FROM jsonb_each(changes) x WHERE x.value IS DISTINCT FROM v.snapshot->x.key)
          THEN RAISE EXCEPTION 'Sin cambios'; END IF;
        UPDATE course_state SET manual=manual||changes,version=version+1,actor=who,reason=args->>'p_reason',
          request_id=gen_random_uuid() WHERE course_id=cid;
        INSERT INTO revision(course_id,edition_id,revision_no,actor,reason,request_id)
          VALUES(cid,e.edition_id,v.revision_no+1,who,reason,request);
        result:=jsonb_build_object('course_id',cid,'success',true,'error',NULL,'new_version',s.version+1);
      END IF;
    ELSIF op='decision' THEN
      IF coalesce(args->>'inspect',args#>>'{confirm,action}')='withdraw' AND d.action='approve' THEN
        SELECT * INTO STRICT v FROM revision WHERE edition_id=e.edition_id AND revision_no=d.revision_no;
        prev:=d.request_id;
      ELSIF coalesce(args->>'inspect',args#>>'{confirm,action}') IS DISTINCT FROM 'publish' OR s.quality<>'complete'
        OR v.state_version<>s.version OR s.manual='{}' OR d.action='withdraw' OR d.revision_no=v.revision_no
        OR clock_timestamp()>=least(f.evidence_until,(e.starts+1)::timestamp AT TIME ZONE e.zone)
      THEN result:=jsonb_build_object('available',false); END IF;
      IF result IS NULL THEN
        ref:=jsonb_build_object('action',CASE WHEN prev IS NULL THEN 'publish' ELSE 'withdraw' END,
          'course',cid,'version',s.version,'revision',v.revision_no,'edition',e.edition_id::text,'date',e.starts,
          'proof',encode(v.digest,'hex'),'name',v.snapshot->>'name','institution',v.snapshot->>'institution_name');
      END IF;
      IF args?'confirm' THEN
        reason:=args->>'reason';
        IF ref IS NULL OR ref<>args->'confirm' THEN result:='{"conflict":true,"committed":false}';
        ELSE
          IF (length(regexp_replace(reason,'^[[:space:]]+|[[:space:]]+$','','g')) BETWEEN 8 AND 1000) IS NOT TRUE THEN RAISE EXCEPTION 'Sin motivo'; END IF;
          IF prev IS NULL THEN
            INSERT INTO observation(round_id,batch,item,attempt,purpose,actor,source_id,course_id,edition_id,revision_no,
              digest,url,observed_at,valid_until,status,matched,observed_date,observed_digest)
              SELECT gen_random_uuid(),b.batch,f.item,r.attempt,'initial',b.operator_hash,f.source_id,cid,e.edition_id,
                v.revision_no,v.digest,f.url,f.captured_at,f.evidence_until,200,true,e.starts,f.raw_hash
                FROM flow_batch b JOIN flow_receipt r USING(batch) WHERE b.batch=f.batch AND r.item=f.item
              RETURNING * INTO STRICT o;
          END IF;
          INSERT INTO decision VALUES(request,cid,e.edition_id,v.revision_no,v.digest,coalesce(o.round_id,d.round_id),
             CASE WHEN prev IS NULL THEN 'approve' ELSE 'withdraw' END,prev,who,reason,statement_timestamp(),
             CASE WHEN prev IS NULL THEN least(f.evidence_until,(e.starts+1)::timestamp AT TIME ZONE e.zone) END)
             RETURNING * INTO STRICT d;
          IF prev IS NULL AND NOT evidence_current(e.edition_id) THEN RAISE EXCEPTION 'Evidencia incompleta'; END IF;
          result:=jsonb_build_object('committed',true,'decisionId',d.request_id,'version',s.version,'at',d.decided_at,'reference',ref);
        END IF;
      ELSIF ref IS NOT NULL THEN
        result:=ref||jsonb_build_object('values',v.snapshot,'display',jsonb_build_object('category',v.snapshot->>'category_name',
          'course_type',v.snapshot->>'course_type','seniority_level',v.snapshot->>'seniority_level','brochure_url',v.snapshot->>'brochure_url'));
      END IF;
    ELSE RAISE EXCEPTION 'Acción no permitida'; END IF;
  END IF;
  IF result IS NULL OR clock_timestamp()>=deadline THEN RAISE EXCEPTION 'Acuse no vigente'; END IF;
  RETURN result;
END $fn$;
REVOKE ALL ON FUNCTION panel_command(text,text) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION panel_command(text,text) TO sm_cert_panel;


-- Solo una referencia aprobada por petición y la instantánea inmutable de esa edición.
CREATE FUNCTION catalogo_privado.live_edition(approval uuid) RETURNS jsonb
 LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
 SELECT to_jsonb(cut) FROM (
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
WHERE d.request_id=approval AND d.action='approve'
  AND d.request_id=catalogo_privado.agreed(d.edition_id) AND catalogo_privado.evidence_current(d.edition_id)
  AND o.purpose='initial' AND o.status=200 AND o.matched AND NOT o.mass_failure AND NOT o.source_down
  AND o.observed_digest=f.raw_hash AND o.observed_date=e.starts AND o.observed_at=f.captured_at
  AND o.observed_at<=v.recorded_at AND v.recorded_at<=d.decided_at
  AND (m.round_id IS NULL OR EXISTS (
    SELECT FROM catalogo_privado.flow_batch x WHERE x.batch=m.batch AND x.station='FG3'
      AND x.phase IN ('running','done') AND m.observed_at>d.decided_at
      AND m.digest=d.digest AND NOT m.mass_failure AND NOT m.source_down))
ORDER BY d.request_id) cut
$fn$;
REVOKE ALL ON FUNCTION live_edition(uuid) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION live_edition(uuid) TO sm_cert_site;

-- Lectura privada del conjunto vivo. Sin ORDER BY variable, nombres de tablas,
-- SQL del solicitante o datos del actor. La vigencia la determina el servidor.
CREATE FUNCTION catalogo_privado.edition_cut(inst uuid,pair bytea) RETURNS jsonb LANGUAGE plpgsql
 SECURITY DEFINER SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE ctx jsonb; snapshot jsonb;
BEGIN
 PERFORM pg_advisory_xact_lock_shared(28031406);
 ctx:=pair_context(inst);
 IF decode(ctx->>'pair','hex') IS DISTINCT FROM pair THEN RAISE EXCEPTION 'Perfil no acreditado'; END IF;
 WITH candidates AS MATERIALIZED (
   SELECT e.edition_id,live_edition(agreed(e.edition_id)) row_data
     FROM edition e JOIN course_state s USING(course_id)
     WHERE s.institution_id=inst AND s.active AND NOT s.archived
 )
 SELECT jsonb_build_object('origin',ctx->>'origin',
   'generation',((SELECT count(*) FROM editorial_log)+(SELECT count(*) FROM observation)+1)::text,
   'rows',coalesce(jsonb_agg(row_data ORDER BY edition_id) FILTER (WHERE row_data IS NOT NULL),'[]'))
 INTO snapshot FROM candidates;
 RETURN snapshot;
END $fn$;
REVOKE ALL ON FUNCTION edition_cut(uuid,bytea) FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION edition_cut(uuid,bytea) TO sm_cert_site;

  SET LOCAL ROLE NONE;
  SET LOCAL search_path=pg_catalog;
  REVOKE sm_catalog_owner,sm_admin_reader FROM postgres GRANTED BY postgres;
  IF (SELECT count(*)=5 AND bool_and(
  NOT (r.rolsuper OR r.rolbypassrls OR r.rolcanlogin OR r.rolinherit OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication)
  AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
  AND NOT EXISTS(SELECT FROM pg_auth_members m JOIN pg_roles u ON m.member=u.oid WHERE m.roleid=r.oid
    AND NOT (u.rolname='postgres' AND m.admin_option AND NOT m.inherit_option AND NOT m.set_option)
    AND NOT (u.rolname=r.rolname||'_client' AND m.grantor='postgres'::regrole AND NOT m.admin_option
      AND NOT m.inherit_option AND m.set_option AND u.rolcanlogin AND NOT u.rolinherit
      AND NOT (u.rolsuper OR u.rolbypassrls OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication)
      AND NOT EXISTS(SELECT FROM pg_auth_members WHERE roleid=u.oid OR (member=u.oid AND roleid<>r.oid))))
  AND NOT has_schema_privilege(r.oid,'catalogo_privado','CREATE')
  AND NOT has_schema_privilege(r.oid,'admin_privado','USAGE,CREATE')
  AND NOT EXISTS(SELECT FROM pg_class t WHERE t.relkind='r' AND t.relnamespace IN
    (to_regnamespace('admin_privado'),to_regnamespace('catalogo_privado')) AND
      has_any_column_privilege(r.oid,t.oid,'SELECT,UPDATE,INSERT,REFERENCES')))
 FROM pg_roles r WHERE r.rolname IN ('sm_cert_site','sm_cert_panel','sm_cert_flow','sm_cert_approve','sm_cert_enrol')) IS NOT TRUE OR (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
         ON p.institution_id=i.id WHERE NOT i.is_active AND NOT p.is_active)<>28
     OR (SELECT count(*) FROM catalogo_privado.institution_profiles WHERE jsonb_array_length(seed_urls)>0)<>19
     OR EXISTS(SELECT FROM catalogo_privado.pair_event)
     OR EXISTS(SELECT FROM pg_roles r, pg_proc p WHERE r.rolname IN ('anon','authenticated','service_role','authenticator',
       'supabase_storage_admin','supabase_realtime_admin') AND p.pronamespace='catalogo_privado'::regnamespace
       AND has_function_privilege(r.oid,p.oid,'EXECUTE'))
  THEN RAISE EXCEPTION 'Permisos o datos incompatibles'; END IF;
  CREATE OR REPLACE VIEW public.studiamatch_version_certificacion
    WITH (security_invoker=true,security_barrier=true) AS SELECT '20261228144341'::text AS version;
  IF NOT EXISTS(SELECT FROM pg_class WHERE oid=marker AND relacl IS NOT DISTINCT FROM original_acl)
  THEN RAISE EXCEPTION 'Recibo discordante'; END IF;
  SELECT (WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
 r AS (SELECT c.*,n.nspname||'.'||c.relname AS label FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.oid IN (SELECT oid FROM ns) OR n.nspname='public'),
 roles AS (SELECT * FROM pg_roles WHERE rolname IN ('sm_catalog_owner','sm_admin_reader')),
 api AS (SELECT oid,rolname,rolsuper FROM pg_roles WHERE rolname IN ('postgres','anon','authenticated','service_role',
   'supabase_storage_admin','supabase_realtime_admin','authenticator')),
 items(x) AS (
 SELECT jsonb_build_array('ns',nspname,pg_get_userbyid(nspowner),nspacl::text) FROM ns
 UNION ALL SELECT jsonb_build_array('role',rolname,rolsuper,rolcanlogin,rolbypassrls,rolinherit,rolcreaterole,rolcreatedb,rolreplication) FROM roles
 UNION ALL SELECT jsonb_build_array('grant',pg_get_userbyid(roleid),pg_get_userbyid(member),CASE WHEN roleid IN (SELECT oid FROM roles) THEN grantor=10 ELSE grantor='supabase_admin'::regrole END,
   admin_option,inherit_option,set_option)
   FROM pg_auth_members WHERE roleid IN (SELECT oid FROM roles) OR member IN (SELECT oid FROM roles)
    OR roleid IN (SELECT oid FROM api WHERE rolname<>'postgres')
    OR (roleid IN ('pg_read_all_data'::regrole,'pg_write_all_data'::regrole) AND member='postgres'::regrole)
 UNION ALL SELECT jsonb_build_array('api',a.rolname,a.rolsuper,
   has_schema_privilege(a.oid,'public','USAGE'),
   pg_has_role(a.oid,'pg_read_all_data','MEMBER'),
   pg_has_role(a.oid,'pg_write_all_data','MEMBER'),pg_has_role(a.oid,'authenticated','USAGE'),
   pg_has_role(a.oid,'authenticated','SET'),has_function_privilege(a.oid,to_regprocedure('public.admin_signed_rpc(text,jsonb,text)'),'EXECUTE'),
   EXISTS(SELECT FROM ns WHERE has_schema_privilege(a.oid,ns.oid,'USAGE,CREATE')),
   ARRAY(SELECT label FROM r WHERE relkind IN ('r','v') AND has_table_privilege(a.oid,r.oid,'SELECT') ORDER BY label COLLATE "C"))
 FROM api a
 UNION ALL SELECT jsonb_build_array('owner',oid::regrole::text,has_schema_privilege(oid,'public','CREATE'),
    has_schema_privilege(oid,'extensions','USAGE,CREATE'),has_database_privilege(oid,current_database(),'CREATE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE'),
    has_function_privilege(oid,to_regprocedure('extensions.hmac(bytea,bytea,text)'),'EXECUTE WITH GRANT OPTION')) FROM roles
 UNION ALL SELECT jsonb_build_array('rel',label,relkind,pg_get_userbyid(relowner),relacl::text,reloptions,relrowsecurity,relforcerowsecurity,
   CASE WHEN relkind='v' THEN pg_get_viewdef(oid,false) WHEN relkind='i' THEN pg_get_indexdef(oid) END) FROM r
 UNION ALL SELECT jsonb_build_array('att',label,attnum,attname,format_type(atttypid,atttypmod),attnotnull,
    attacl::text,attgenerated,attidentity,pg_get_expr(adbin,adrelid)) FROM r JOIN pg_attribute ON attrelid=r.oid
    LEFT JOIN pg_attrdef ON adrelid=attrelid AND adnum=attnum WHERE attnum>0
 UNION ALL SELECT jsonb_build_array('chk',label,conname,convalidated,pg_get_constraintdef(c.oid)) FROM r JOIN pg_constraint c ON conrelid=r.oid
 UNION ALL SELECT jsonb_build_array('trg',label,tgenabled,CASE WHEN NOT tgisinternal THEN pg_get_triggerdef(t.oid) END)
   FROM r JOIN pg_trigger t ON tgrelid=r.oid
 UNION ALL SELECT jsonb_build_array('rule',label,rulename,ev_enabled,pg_get_ruledef(w.oid)) FROM r JOIN pg_rewrite w ON ev_class=r.oid
   WHERE rulename<>'_RETURN'
 UNION ALL SELECT jsonb_build_array('rls',label,polname,polcmd,polpermissive,
   ARRAY(SELECT pg_get_userbyid(u) FROM unnest(polroles) u),pg_get_expr(polqual,polrelid),pg_get_expr(polwithcheck,polrelid))
   FROM r JOIN pg_policy ON polrelid=r.oid
 UNION ALL SELECT jsonb_build_array('fn',pg_get_functiondef(p.oid),pg_get_userbyid(proowner),proacl::text)
   FROM pg_proc p WHERE pronamespace IN (SELECT oid FROM ns) OR pronamespace='public'::regnamespace
)
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items) INTO actual;
  IF actual IS DISTINCT FROM '4fdff3f699b103c81dc700ac06ebf55ee20a7847f6c19e1adbda162877d96ed5' THEN RAISE EXCEPTION 'Inventario 007 incompatible'; END IF;
END
$certificacion$;
