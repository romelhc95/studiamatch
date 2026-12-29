DO $certificacion$
DECLARE
  actual text;
  panel text;
  original text;
  replacement text;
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
  IF (((SELECT count(*)=5 AND bool_and(
  NOT (r.rolsuper OR r.rolbypassrls OR r.rolcanlogin OR r.rolinherit OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication)
  AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
  AND NOT EXISTS(SELECT FROM pg_auth_members m JOIN pg_roles u ON m.member=u.oid WHERE m.roleid=r.oid
    AND NOT (u.rolname='postgres' AND m.admin_option AND NOT m.inherit_option AND NOT m.set_option)
    AND NOT (u.rolname=r.rolname||'_client' AND m.grantor='postgres'::regrole AND NOT m.admin_option
      AND NOT m.inherit_option AND m.set_option AND u.rolcanlogin AND NOT u.rolinherit
      AND NOT (u.rolsuper OR u.rolbypassrls OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication)
      AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=u.oid AND roleid<>r.oid)
      AND (SELECT count(*)=1 AND bool_and(a.grantor=10 AND a.member='postgres'::regrole
            AND a.admin_option AND NOT a.inherit_option AND NOT a.set_option)
           FROM pg_auth_members a WHERE a.roleid=u.oid)))
  AND NOT has_schema_privilege(r.oid,'catalogo_privado','CREATE')
  AND NOT has_schema_privilege(r.oid,'admin_privado','USAGE,CREATE')
  AND NOT EXISTS(SELECT FROM pg_class t WHERE t.relkind='r' AND t.relnamespace IN
    (to_regnamespace('admin_privado'),to_regnamespace('catalogo_privado')) AND
      has_any_column_privilege(r.oid,t.oid,'SELECT,UPDATE,INSERT,REFERENCES')))
 FROM pg_roles r WHERE r.rolname IN ('sm_cert_site','sm_cert_panel','sm_cert_flow','sm_cert_approve','sm_cert_enrol')) AND (SELECT count(*)=5 AND bool_and(
  (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT inherit_option AND NOT set_option)
   FROM pg_auth_members WHERE roleid=r.oid))
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol','sm_cert_panel','sm_cert_site','sm_cert_flow','sm_cert_approve'))
 AND (SELECT count(*) IN (0,5) AND coalesce(bool_and(NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
   AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
   AND (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT set_option AND NOT inherit_option)
        FROM pg_auth_members WHERE roleid=r.oid)),true)
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol_client','sm_cert_panel_client','sm_cert_site_client','sm_cert_flow_client','sm_cert_approve_client'))) AND (WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='1774205611ef40fd90f602f389e7f69497733f33d5ffdf5668ae4c3fdbf3f4cf' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152')
       AND right(statements[1],15)=('$certifica'||'cion$') THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE
  THEN RAISE EXCEPTION 'Se exige 009 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;

  -- El corte de 009 debe estar intacto. Nunca reclasificar un piloto previo.
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.institution_profiles,
    catalogo_privado.pair_event,catalogo_privado.source_proposal,catalogo_privado.flow_batch,
    catalogo_privado.intake,catalogo_privado.courses IN SHARE MODE;
  IF EXISTS(SELECT FROM catalogo_privado.pair_event UNION ALL SELECT FROM catalogo_privado.flow_batch
            UNION ALL SELECT FROM catalogo_privado.source_proposal UNION ALL SELECT FROM catalogo_privado.intake
            UNION ALL SELECT FROM catalogo_privado.courses)
    OR (SELECT count(*) FROM catalogo_privado.institutions WHERE NOT is_active)<>28
    OR (SELECT count(*) FROM catalogo_privado.institutions)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles WHERE NOT is_active
        AND site_type IN ('ecommerce','spa_js_heavy','traditional_ssr'))<>28
  THEN RAISE EXCEPTION 'Piloto de tipos incompatible'; END IF;

  -- Un único ciclo por tipo. La baja referencia la autorización del mismo par.
  ALTER TABLE catalogo_privado.institution_profiles ADD UNIQUE(institution_id,site_type);
  ALTER TABLE catalogo_privado.pair_event
    ADD COLUMN extra_seed text CHECK(extra_seed IS NULL OR
      (active AND origin='https://posgrado.utec.edu.pe' AND site_type='traditional_ssr'
        AND extra_seed='https://posgrado.utec.edu.pe/cursos/programa-en-python')),
    DROP CONSTRAINT pair_event_active_key,
    ADD COLUMN site_type text NOT NULL CHECK(site_type IN ('ecommerce','spa_js_heavy','traditional_ssr')),
    ADD UNIQUE(site_type,active),
    ADD FOREIGN KEY(institution_id,site_type) REFERENCES catalogo_privado.institution_profiles(institution_id,site_type),
    ADD UNIQUE(order_id,institution_id,origin,pair_hash),
    ADD FOREIGN KEY(previous_id,institution_id,origin,pair_hash)
      REFERENCES catalogo_privado.pair_event(order_id,institution_id,origin,pair_hash);
  CREATE UNIQUE INDEX pilot_origin ON catalogo_privado.pair_event(origin) WHERE active;

  -- Una admisión por ficha incluso si se pierde la respuesta del motor.
  CREATE UNIQUE INDEX pilot_fg2_once ON catalogo_privado.flow_batch(institution_id) WHERE station='FG2';
  IF EXISTS(SELECT FROM catalogo_privado.flow_control WHERE engine IS NOT NULL)
    THEN RAISE EXCEPTION 'Motor anterior sin revisar'; END IF;
  -- Sustitución literal sobre la definición de 009 ya cotejada. Ninguna entrada externa.
  panel:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:=$original$      patch:=args->'sealed';
      IF (args->>'station'='FG2' AND patch-ARRAY['provider','model','iv','tag','cipher']='{}'
        AND patch->>'provider' ~ '^[a-z0-9_-]{1,40}$' AND patch->>'model' ~ '^[a-zA-Z0-9_.:-]{1,100}$'
        AND patch->>'iv' ~ '^[a-f0-9]{24}$' AND patch->>'tag' ~ '^[a-f0-9]{32}$'
        AND length(patch->>'cipher') BETWEEN 16 AND 4096 AND patch->>'cipher' ~ '^[a-f0-9]+$') IS NOT TRUE THEN RAISE EXCEPTION 'Proveedor inválido'; END IF;
      UPDATE flow_control SET engine=patch,configured_at=clock_timestamp() WHERE station='FG2';
    END IF;
    result:=accounts('setting',jsonb_build_object('name',args->>'action','station',args->>'station','reason',reason),who);
$original$;
  replacement:=$replacement$      IF EXISTS(SELECT FROM flow_batch WHERE station='FG2' AND phase='running' AND lease_until>clock_timestamp())
        THEN RAISE EXCEPTION 'FG2 en curso'; END IF;
      patch:=NULLIF(args->'sealed','null'::jsonb);
      IF (args->>'station'='FG2' AND args ? 'sealed' AND
          (patch IS NULL OR patch IN ('{"provider":"cloudflare","model":"llama-3.3-70b-instruct-fp8-fast"}'::jsonb,
                                     '{"provider":"cloudflare","model":"llama-3.1-8b-instruct"}'::jsonb)
           OR (patch-ARRAY['iv','tag','cipher'] IN ('{"provider":"openai","model":"gpt-4.1-mini"}'::jsonb,
                                                   '{"provider":"openai","model":"gpt-4.1-nano"}'::jsonb)
             AND jsonb_typeof(patch->'iv')='string' AND patch->>'iv' ~ '^[a-f0-9]{24}$'
             AND jsonb_typeof(patch->'tag')='string' AND patch->>'tag' ~ '^[a-f0-9]{32}$'
             AND jsonb_typeof(patch->'cipher')='string' AND length(patch->>'cipher') BETWEEN 16 AND 4096
             AND patch->>'cipher' ~ '^([a-f0-9]{2})+$'))) IS NOT TRUE THEN RAISE EXCEPTION 'Proveedor inválido'; END IF;
      UPDATE flow_control SET engine=patch,configured_at=clock_timestamp() WHERE station='FG2';
    END IF;
    result:=accounts('setting',jsonb_build_object('name',CASE WHEN args->>'action'='engine' THEN
      coalesce('engine/'||(patch->>'provider')||'/'||(patch->>'model'),'engine/rules') ELSE 'schedule' END,
      'station',args->>'station','reason',reason),who);
$replacement$;
  IF position(original IN panel)=0 THEN RAISE EXCEPTION 'Panel no compatible'; END IF;
  EXECUTE replace(panel,original,replacement);

  -- La propuesta ya identifica la única ficha del ensayo antes de aprobar el origen.
  ALTER TABLE catalogo_privado.source_proposal
    ADD COLUMN listing_hash bytea NOT NULL CHECK(octet_length(listing_hash)=32),
    ADD COLUMN detail_url text NOT NULL CHECK(starts_with(detail_url,origin||'/')
      AND length(detail_url)<=2048 AND detail_url !~ '[[:cntrl:][:space:]?#]'),
    ADD UNIQUE(institution_id);
  ALTER TABLE catalogo_privado.intake ADD UNIQUE(institution_id);
  ALTER TABLE catalogo_privado.courses ADD UNIQUE(institution_id);
  ALTER TABLE catalogo_privado.observation
    ADD COLUMN monitor_raw bytea CHECK (monitor_raw IS NULL OR
      (purpose='monitor' AND status=200 AND octet_length(monitor_raw)=32)),
    ADD COLUMN monitor_facts bytea CHECK (monitor_facts IS NULL OR
      (monitor_raw IS NOT NULL AND octet_length(monitor_facts)=32));

CREATE OR REPLACE FUNCTION catalogo_privado.pair_context(who uuid) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE
  data jsonb;
  source_slug text;
  website text;
  effective jsonb;
  extra text;
  canonical CONSTANT text := 'https://dmc.pe/categoria-producto/cursos';
BEGIN
  PERFORM pg_advisory_xact_lock_shared(28031406);
  SELECT jsonb_build_object('origin',a.origin,'seeds',p.seed_urls,'pair',encode(a.pair_hash,'hex'),
    'profile',to_jsonb(p)-'is_active'),i.slug,i.website_url,a.extra_seed INTO STRICT data,source_slug,website,extra
  FROM institutions i JOIN institution_profiles p ON i.id=p.institution_id
  JOIN pair_event a ON a.institution_id=i.id AND a.active
  WHERE i.id=who AND i.is_active AND p.is_active AND a.site_type=p.site_type
    AND NOT EXISTS(SELECT FROM pair_event x WHERE x.previous_id=a.order_id AND NOT x.active)
    AND a.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'));
  -- La autorización se coteja arriba con el par original. Solo se proyecta el índice de DMC.
  IF source_slug='dmc' OR data->>'origin'='https://dmc.pe' THEN
    IF (source_slug='dmc' AND data#>>'{profile,site_type}'='ecommerce' AND data->>'origin'='https://dmc.pe'
        AND (website='https://dmc.pe' OR starts_with(website,'https://dmc.pe/'))
        AND jsonb_array_length(data->'seeds')=4
        AND (data#>>'{profile,max_courses_per_run}')::int>0
        AND (SELECT count(*) FILTER (WHERE url=canonical||'/')=1
             AND count(*) FILTER (WHERE url=canonical)=0
             AND bool_and(url='https://dmc.pe' OR starts_with(url,'https://dmc.pe/'))
             FROM jsonb_array_elements_text(data->'seeds') s(url))) IS NOT TRUE
    THEN RAISE EXCEPTION 'Perfil DMC incompatible'; END IF;
    SELECT jsonb_agg(CASE WHEN url=canonical||'/' THEN canonical ELSE url END ORDER BY pos)
      INTO effective FROM jsonb_array_elements_text(data->'seeds') WITH ORDINALITY s(url,pos);
    data:=jsonb_set(jsonb_set(data,'{seeds}',effective),'{profile,seed_urls}',effective);
  END IF;
  IF extra IS NOT NULL THEN
    IF (data->'seeds') ? extra THEN RAISE EXCEPTION 'Semilla repetida'; END IF;
    effective:=(data->'seeds')||jsonb_build_array(extra);
    data:=jsonb_set(jsonb_set(data,'{seeds}',effective),'{profile,seed_urls}',effective);
  END IF;
  RETURN data;
END $fn$;

CREATE OR REPLACE FUNCTION catalogo_privado.approve_origin(who uuid, proposal uuid, approval uuid, actor bytea, origin text,
  pair bytea, until_at timestamptz) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
DECLARE ctx jsonb:=pair_context(who);
BEGIN
  IF (ctx->>'origin'=$5 AND decode(ctx->>'pair','hex')=pair AND approval IS NOT NULL
     AND actor IS NOT NULL AND isfinite(until_at) AND until_at>clock_timestamp()) IS NOT TRUE
  THEN RAISE EXCEPTION 'Origen no acreditado'; END IF;
  UPDATE source_proposal p SET approval_id=approval,approved_by=actor,approved_at=clock_timestamp(),valid_until=until_at
    WHERE p.institution_id=who AND p.source_id=proposal AND p.origin=$5 AND p.approval_id IS NULL
      AND EXISTS(SELECT FROM flow_batch b JOIN flow_receipt r USING(batch,station,institution_id)
        WHERE b.phase='done' AND b.station='FG1' AND r.outcome='recorded'
          AND b.batch=p.batch AND r.item=p.item AND b.institution_id=who AND b.operator_hash<>actor);
  IF NOT FOUND THEN RAISE EXCEPTION 'Propuesta no disponible'; END IF;
  RETURN approval;
END $fn$;

CREATE OR REPLACE FUNCTION catalogo_privado.admit_station(q jsonb) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER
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
      AND CASE WHEN st='FG1' THEN (ctx->'seeds') ? address
        AND NOT EXISTS(SELECT FROM source_proposal WHERE institution_id=who)
        ELSE source_valid(src,who,address,t)
          AND EXISTS(SELECT FROM source_proposal p WHERE p.source_id=src AND p.institution_id=who
            AND p.origin=ctx->>'origin' AND p.detail_url=address) END
      AND (st<>'FG2' OR NOT EXISTS(SELECT FROM intake WHERE institution_id=who))
      AND (ctx->>'origin'<>'https://posgrado.utec.edu.pe' OR address='https://posgrado.utec.edu.pe/cursos/programa-en-python')
      AND (ctx->>'origin'<>'https://www.datapath.ai' OR address='https://www.datapath.ai/rutas/bootcamp-data-engineer')
      AND (ctx->>'origin'<>'https://www.educacionit.com' OR address='https://www.educacionit.com/curso-de-python-con-ia')
      AND (ctx->>'origin'<>'https://dmc.pe' OR address=CASE WHEN st='FG1'
        THEN 'https://dmc.pe/categoria-producto/cursos' ELSE 'https://dmc.pe/producto/curso-mlops-llmops' END)
      AND (st<>'FG3' OR EXISTS(SELECT FROM decision d JOIN course_state c USING(course_id)
        JOIN intake i USING(capture_id) WHERE d.request_id=(q->>'approval')::uuid AND d.request_id=agreed(d.edition_id)
        AND c.url=address AND i.source_id=src))) IS NOT TRUE THEN RAISE EXCEPTION 'Sin permiso para la ficha'; END IF;
  -- Un intento abandonado caduca sin generar una segunda observación.
  UPDATE flow_batch SET phase='failed' WHERE station=st AND phase='running' AND (lease_until<=t
    OR EXISTS(SELECT FROM pair_event e WHERE NOT e.active AND e.institution_id=flow_batch.institution_id));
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

CREATE OR REPLACE FUNCTION catalogo_privado.run_station(q jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
  SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
DECLARE
  who uuid:=(q->>'institution')::uuid; ctx jsonb:=pair_context(who);
  st text:=q->>'station'; job uuid:=(q->>'job')::uuid; src uuid:=(q->>'source')::uuid;
  url_in text:=q->>'url'; actor bytea:=decode(q->>'actor','hex'); response int:=(q->>'status')::int;
  t timestamptz; deadline timestamptz; event uuid:=gen_random_uuid(); att uuid:=gen_random_uuid();
  course uuid; category uuid; edition_no bigint; fields jsonb:=q->'fields'; start_on date;
  is_dmc boolean:=url_in='https://dmc.pe/producto/curso-mlops-llmops' AND ctx->>'origin'='https://dmc.pe';
  facts jsonb:=q->'dmc';
  motor jsonb; trace jsonb:=coalesce(q->'inference','{"used":false}'::jsonb);
  observed bytea:=decode(q->>'raw','hex'); d decision; result jsonb; ok boolean;
BEGIN
  IF (st IN ('FG1','FG2','FG3') AND jsonb_typeof(q)='object' AND q->>'pair'=ctx->>'pair'
    AND starts_with(url_in,(ctx->>'origin')||'/') AND url_in !~ '[[:cntrl:]#]' AND length(url_in)<=2048
    AND (st='FG1')=(src IS NULL) AND (st<>'FG1' OR (ctx->'seeds') ? url_in)
    AND octet_length(actor)=32 AND response BETWEEN 100 AND 599
    AND (response<>200 OR octet_length(observed)=32)) IS NOT TRUE
  THEN RAISE EXCEPTION 'Entrada FG no acreditada'; END IF;
  IF q ? 'dmc' AND (is_dmc AND st IN ('FG2','FG3') AND response=200) IS NOT TRUE
  THEN RAISE EXCEPTION 'Evidencia fuera de ámbito'; END IF;
  PERFORM pg_advisory_xact_lock(28031407);
  PERFORM authorized_job(q);
  t:=statement_timestamp();
  IF st<>'FG1' THEN
    SELECT least(valid_until,t+CASE WHEN st='FG2' THEN interval '7 days' ELSE interval '1 day' END) INTO STRICT deadline FROM source_proposal
      WHERE source_id=src AND detail_url=url_in AND origin=ctx->>'origin' AND source_valid(src,who,url_in,t);
  END IF;
  INSERT INTO flow_attempt VALUES(job,att,1,t,response);
  IF st<>'FG3' THEN
    INSERT INTO flow_receipt(batch,item,attempt,station,institution_id,outcome)
      VALUES(job,att,1,st,who,CASE WHEN response=200 THEN 'recorded' ELSE 'failed' END);
  END IF;
  IF st='FG1' AND response=200 THEN
    IF (jsonb_typeof(q->'candidate')='string' AND starts_with(q->>'candidate',(ctx->>'origin')||'/')
        AND (ctx->>'origin' NOT IN ('https://posgrado.utec.edu.pe','https://www.educacionit.com','https://www.datapath.ai') OR q->>'candidate'=url_in)
        AND (ctx->>'origin'<>'https://dmc.pe' OR q->>'candidate'='https://dmc.pe/producto/curso-mlops-llmops')) IS NOT TRUE
    THEN RAISE EXCEPTION 'Falta evidencia de ficha única'; END IF;
    INSERT INTO source_proposal(source_id,institution_id,batch,item,origin,profile_hash,proposed_at,listing_hash,detail_url)
      SELECT event,who,job,att,ctx->>'origin',sha256(convert_to(to_jsonb(p)::text,'UTF8')),t,observed,q->>'candidate'
      FROM institution_profiles p WHERE institution_id=who;
    result:=jsonb_build_object('proposal',event);
  ELSIF st='FG2' AND response=200 THEN
    course:=(fields->>'course')::uuid; category:=(fields->>'category')::uuid;
    edition_no:=(fields->>'edition')::bigint; start_on:=(fields->>'start')::date;
    IF (jsonb_typeof(q->'stages')='array' AND jsonb_array_length(q->'stages')=3
      AND q#>>'{stages,0,stage}'='normalized' AND q#>>'{stages,1,stage}'='enriched'
      AND q#>>'{stages,2,stage}'='classified' AND jsonb_typeof(fields)='object' AND fields-ARRAY['course','category','category_name','edition','name','slug','start',
        'zone','authority','price_pen','price_status','duration','description_long','mode','course_type']='{}'::jsonb
      AND NOT EXISTS(SELECT FROM jsonb_each(fields) f WHERE jsonb_typeof(f.value) NOT IN ('string','number','null'))
      AND category IS NOT NULL AND length(btrim(fields->>'category_name'))>0
      AND EXISTS(SELECT FROM pg_timezone_names WHERE name=fields->>'zone')
      AND start_on>=(t AT TIME ZONE (fields->>'zone'))::date AND (fields->>'start')=start_on::text
      AND coalesce((fields->>'price_pen')::numeric,0)>=0
      AND length(btrim(fields->>'name')) BETWEEN 1 AND 512) IS NOT TRUE
    THEN RAISE EXCEPTION 'Clasificación incompleta'; END IF;
    SELECT engine INTO STRICT motor FROM flow_control WHERE station='FG2';
    IF (trace='{"used":false,"reason":"no_literal"}'::jsonb AND motor IS NOT NULL AND NOT is_dmc
       AND length(btrim(fields->>'description_long')) BETWEEN 1 AND 1000
       AND (fields->>'duration' IS NULL OR fields->>'mode' IS NULL)) IS NOT TRUE AND
       (trace='{"used":false}'::jsonb AND (motor IS NULL OR nullif(btrim(fields->>'description_long'),'') IS NULL
        OR (fields->>'duration' IS NOT NULL AND fields->>'mode' IS NOT NULL))) IS NOT TRUE AND
       (motor IS NOT NULL AND NOT is_dmc AND trace-ARRAY['duration','mode']=
          (motor-ARRAY['iv','tag','cipher'])||'{"used":true}'::jsonb
        AND jsonb_typeof(trace->'duration')='boolean' AND jsonb_typeof(trace->'mode')='boolean'
        AND length(btrim(fields->>'description_long')) BETWEEN 1 AND 1000
        AND NOT EXISTS(SELECT FROM unnest(ARRAY['duration','mode']) k
          WHERE (trace->>k)::boolean AND (length(btrim(fields->>k)) BETWEEN 1 AND 100
            AND jsonb_typeof(fields->k)='string'
            AND strpos(fields->>'description_long',fields->>k)>0) IS NOT TRUE)) IS NOT TRUE
    THEN RAISE EXCEPTION 'Procedencia de extracción incompatible'; END IF;
    -- La ficha no determina el precio cobrable ni la modalidad. El contenido
    -- visible, las ofertas y el producto quedan comprometidos por separado.
    IF is_dmc AND (facts=jsonb_build_object('version','dmc-v1','url',url_in,'name',fields->>'name',
        'start',start_on::text,'duration',fields->>'duration','mode',NULL,'description_long',NULL,
        'course_type','course','price_pen',NULL,'price_status','consultar',
        'content',facts->>'content','offer',facts->>'offer','product',facts->>'product')
        AND fields @> (facts-ARRAY['version','url','product','offer','content'])
        AND fields->>'duration' ~ '^[1-9][0-9]{0,2} horas( académicas)?$'
        AND facts->>'content' ~ '^[a-f0-9]{64}$' AND facts->>'product' ~ '^[a-f0-9]{64}$'
        AND facts->>'offer' ~ '^[a-f0-9]{64}$') IS NOT TRUE
    THEN RAISE EXCEPTION 'Captura DMC v1 incompleta'; END IF;
    INSERT INTO intake VALUES(event,job,att,src,who,url_in,t,observed,(q->>'rawRef')::uuid,ARRAY[start_on],deadline);
    INSERT INTO categories VALUES(category,fields->>'category_name') ON CONFLICT(id) DO NOTHING;
    IF NOT EXISTS(SELECT FROM categories k WHERE k.id=category AND k.name=fields->>'category_name')
    THEN RAISE EXCEPTION 'Categoría discordante'; END IF;
    FOR result IN SELECT value FROM jsonb_array_elements(q->'stages') LOOP
      INSERT INTO stage_result(capture_id,stage,version,attempt,done,output_ref,output_hash,category_id,verified,field_sources)
        VALUES(event,result->>'stage',1,1,true,(result->>'ref')::uuid,decode(result->>'digest','hex'),
          CASE WHEN result->>'stage'='classified' THEN category END,result->>'stage'='classified',
          CASE WHEN result->>'stage'='classified' THEN jsonb_build_object('raw',encode(observed,'hex'),'origin',url_in,'inference',trace)
            || CASE WHEN is_dmc THEN jsonb_build_object('dmc',facts,
                 'edition',edition_no::text,'zone',fields->>'zone','course',course,'pair',ctx->>'pair')
               ELSE '{}'::jsonb END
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
    IF is_dmc THEN
      -- Una discrepancia se registra como observación negativa, incluso con
      -- HTTP 200. El cliente no decide la igualdad ni sustituye la huella bruta.
      ok:=response=200 AND q->'massFailure'='false' AND EXISTS(
        SELECT FROM revision v JOIN intake f USING(capture_id)
        JOIN stage_result z ON z.capture_id=f.capture_id AND z.version=v.stage_version
        JOIN edition e ON e.edition_id=v.edition_id AND e.course_id=v.course_id
        JOIN observation init ON init.round_id=d.round_id AND init.purpose='initial'
        WHERE (v.course_id,v.edition_id,v.revision_no,v.digest)=(d.course_id,d.edition_id,d.revision_no,d.digest)
          AND f.source_id=src AND f.url=url_in AND f.institution_id=who AND init.observed_digest=f.raw_hash
          AND z.stage='classified' AND z.done AND z.verified AND facts->>'version'='dmc-v1'
          AND z.field_sources=jsonb_build_object('inference','{"used":false}'::jsonb,'origin',url_in,'raw',encode(f.raw_hash,'hex'),
            'dmc',facts,'edition',e.edition_id::text,'zone',e.zone,'course',v.course_id,'pair',ctx->>'pair')
          AND q->'baseline'=jsonb_build_object('course',v.course_id,'edition',e.edition_id::text,
            'revision',v.revision_no,'round',d.round_id,'capture',f.capture_id,
            'raw',encode(f.raw_hash,'hex'),'zone',e.zone,'start',e.starts)
          AND q->>'digest'=encode(d.digest,'hex') AND q->>'date'=e.starts::text
          AND facts->>'start'=e.starts::text);
    ELSE
      -- Fecha y digest editorial no acreditan el contenido recibido en FG2.
      IF response=200 AND q->'matched'='true' AND NOT EXISTS(
        SELECT FROM revision v JOIN intake f USING(capture_id)
        WHERE v.course_id=d.course_id AND v.edition_id=d.edition_id AND v.revision_no=d.revision_no
          AND v.digest=d.digest AND f.source_id=src AND f.url=url_in AND f.raw_hash=observed)
      THEN RAISE EXCEPTION 'Captura distinta de la revisión acordada'; END IF;
      ok:=response=200 AND q->'matched'='true' AND q->'massFailure'='false'
        AND (q->>'date')::date=(SELECT starts FROM edition WHERE edition_id=d.edition_id)
        AND q->>'digest'=encode(d.digest,'hex');
    END IF;
    INSERT INTO observation(round_id,batch,item,attempt,purpose,actor,source_id,course_id,edition_id,revision_no,
        digest,url,observed_at,valid_until,status,matched,observed_date,observed_digest,mass_failure,monitor_raw,monitor_facts)
      VALUES(event,job,att,1,'monitor',actor,src,d.course_id,d.edition_id,d.revision_no,d.digest,url_in,t,
        least(deadline,d.valid_until),response,coalesce(ok,false),(q->>'date')::date,decode(q->>'digest','hex'),
        (q->>'massFailure')::boolean,
        CASE WHEN is_dmc AND response=200 THEN observed END,
        CASE WHEN is_dmc AND response=200 THEN sha256(convert_to(facts::text,'UTF8')) END)
      RETURNING jsonb_build_object('round',round_id,'down',source_down,'incident',incident_at) INTO result;
  END IF;
  UPDATE flow_batch SET phase=CASE WHEN st='FG3' OR response=200 THEN 'done' ELSE 'failed' END WHERE batch=job;
  UPDATE flow_control SET paused=true,circuit_open=true WHERE station=st;
  RETURN coalesce(result,'{}')||jsonb_build_object('job',job,'status',response);
END $fn$;

  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261229200357'::text AS version;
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
  IF actual IS DISTINCT FROM 'b064ef0223ecbb4673d0f9e6119f4c93d46c01005a22900d5f6a8a15e63d23e6' THEN RAISE EXCEPTION 'Inventario 010 %',actual; END IF;
END
$certificacion$;
