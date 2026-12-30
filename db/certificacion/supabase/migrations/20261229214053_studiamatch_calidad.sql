DO $certificacion$
DECLARE
  actual text;
  definition text;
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='b064ef0223ecbb4673d0f9e6119f4c93d46c01005a22900d5f6a8a15e63d23e6' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357')
       AND right(statements[1],15)=('$certifica'||'cion$') THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 010 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;

  -- El corte de 010 debe estar intacto. Nunca reclasificar un piloto previo.
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.institution_profiles,
    catalogo_privado.pair_event,catalogo_privado.source_proposal,catalogo_privado.flow_batch,
    catalogo_privado.intake,catalogo_privado.courses,catalogo_privado.flow_control IN SHARE MODE;
  IF EXISTS(SELECT FROM catalogo_privado.flow_control WHERE engine IS NOT NULL)
    THEN RAISE EXCEPTION 'Elegir Solo reglas antes de instalar 011'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pair_event UNION ALL SELECT FROM catalogo_privado.flow_batch
            UNION ALL SELECT FROM catalogo_privado.source_proposal UNION ALL SELECT FROM catalogo_privado.intake
            UNION ALL SELECT FROM catalogo_privado.courses)
    OR (SELECT count(*) FROM catalogo_privado.institutions WHERE NOT is_active)<>28
    OR (SELECT count(*) FROM catalogo_privado.institutions)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles)<>28
    OR (SELECT count(*) FROM catalogo_privado.institution_profiles WHERE NOT is_active
        AND site_type IN ('ecommerce','spa_js_heavy','traditional_ssr'))<>28
  THEN RAISE EXCEPTION 'Piloto de tipos incompatible'; END IF;


  -- Sin autorización explícita se permite el trabajo editorial, nunca publicación automática.
  ALTER TABLE catalogo_privado.pair_event
    ADD COLUMN extractor bytea CHECK(active AND octet_length(extractor)=32 OR extractor IS NULL),
    ADD COLUMN auto_until timestamptz CHECK(auto_until IS NULL OR
      (extractor IS NOT NULL AND isfinite(auto_until) AND auto_until>recorded_at AND auto_until<=recorded_at+interval '7 days'));
  ALTER TABLE catalogo_privado.flow_receipt ADD COLUMN issue text
    CHECK(issue IS NULL OR (outcome='failed' AND station IN ('FG1','FG2') AND issue IN ('identity','date','schedule','classification','evidence')));

  -- La URL es la ya acreditada por job_key y, para FG2, por la propuesta.
  ALTER TABLE catalogo_privado.flow_receipt ADD COLUMN issue_url text
    CHECK ((issue_url IS NULL)=(issue IS NULL) AND (issue_url IS NULL OR
      (length(issue_url)<=2048 AND issue_url ~ '^https://[a-z0-9.-]+/[^[:space:]?#]+$')));

  -- El panel solo recibe nombres y revisión. Los sobres permanecen en FG2.
  definition:=pg_get_functiondef('catalogo_privado.schedule_status()'::regprocedure);
  original:=$old$'provider',engine->>'provider','model',engine->>'model',$old$;
  replacement:=$new$'generation',coalesce(extract(epoch FROM configured_at)::text,'0'),
  'chain',(SELECT coalesce(jsonb_agg(x-ARRAY['iv','tag','cipher'] ORDER BY pos),'[]')
           FROM jsonb_array_elements(CASE jsonb_typeof(engine) WHEN 'object' THEN jsonb_build_array(engine)
                ELSE engine END) WITH ORDINALITY AS entry(x,pos)),
  'provider',coalesce(engine->>'provider',engine#>>'{0,provider}'),
  'model',coalesce(engine->>'model',engine#>>'{0,model}'),$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Horario incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  -- Una modificación sobre la versión vista. El cliente nunca recibe las claves para ordenar.
  CREATE FUNCTION catalogo_privado.engine_order(prior jsonb, args jsonb) RETURNS jsonb
    LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog AS $fn$
  DECLARE
    items jsonb:=CASE jsonb_typeof(prior) WHEN 'object' THEN jsonb_build_array(prior) ELSE coalesce(prior,'[]') END;
    change text:=args->>'change'; provider text:=args->>'provider'; pos int; dest int;
    item jsonb; seen text[]:='{}';
  BEGIN
    IF (args->>'station'='FG2' AND jsonb_typeof(args->'generation')='string' AND
        args-ARRAY['station','action','change','generation','reason','provider','sealed','slot']='{}'
        AND (args?'sealed')=(change='put') AND (args?'slot')=(change='put') AND
        CASE WHEN change='rules' THEN NOT args?'provider'
          ELSE provider IN ('openai','groq','mistral','google','cloudflare') END) IS NOT TRUE
      THEN RAISE EXCEPTION 'Configuración no acreditada'; END IF;
    SELECT n-1 INTO pos FROM jsonb_array_elements(items) WITH ORDINALITY AS p(x,n) WHERE x->>'provider'=provider;
    IF change='rules' THEN RETURN NULL;
    ELSIF change='put' AND args#>>'{sealed,provider}'=provider THEN
      IF (args->'slot' IN ('0','1','2') AND (args->>'slot')::integer<=jsonb_array_length(items)
          AND (pos IS NULL OR pos=(args->>'slot')::integer)) IS NOT TRUE
        THEN RAISE EXCEPTION 'Posición o proveedor duplicado'; END IF;
      items:=jsonb_set(items,ARRAY[args->>'slot'],args->'sealed');
    ELSIF pos IS NOT NULL AND change='remove' THEN items:=items-pos;
    ELSIF pos IS NOT NULL AND change IN ('up','down') THEN
      dest:=pos+CASE change WHEN 'up' THEN -1 ELSE 1 END;
      IF dest<0 OR dest>=jsonb_array_length(items) THEN RAISE EXCEPTION 'Posición inválida'; END IF;
      items:=jsonb_set(jsonb_set(items,ARRAY[pos::text],items->dest),ARRAY[dest::text],items->pos);
    ELSE RAISE EXCEPTION 'Cambio de proveedor inválido'; END IF;
    FOR item IN SELECT value FROM jsonb_array_elements(items) LOOP
      IF (length(item->>'model') BETWEEN 1 AND 80 AND NOT (item->>'provider'=ANY(seen)) AND (
        (item->>'provider'='cloudflare' AND item-ARRAY['provider','model']='{}'
          AND item->>'model' ~ '^llama-(3[.]3-70b-instruct-fp8-fast|3([.]1)?-8b-instruct)$')
        OR (item-ARRAY['provider','model','iv','tag','cipher']='{}'
          AND CASE item->>'provider'
            WHEN 'openai' THEN item->>'model' ~ '^gpt-(4o(-mini)?|4[.]1(-mini|-nano)?|5([.][0-9]+)?(-mini|-nano)?)(-[0-9]{4}-[0-9]{2}-[0-9]{2})?$'
            WHEN 'groq' THEN item->>'model' ~ '^(gpt-oss-(20|120)b|llama-3[.]3-70b-versatile|llama-3[.]1-8b-instant)$'
            WHEN 'google' THEN item->>'model' ~ '^gemini-(2[.]5|3([.][0-9]+)?)-(flash(-lite)?|pro)(-preview(-[0-9]{2}-[0-9]{2})?)?$'
            WHEN 'mistral' THEN item->>'model' ~ '^(mistral-(small|medium|large)|ministral-(3b|8b|14b))(-[0-9]{1,2})?-(latest|[0-9]{4})$'
            ELSE false END
          AND jsonb_typeof(item->'iv')='string' AND item->>'iv' ~ '^[a-f0-9]{24}$'
          AND jsonb_typeof(item->'tag')='string' AND item->>'tag' ~ '^[a-f0-9]{32}$'
          AND jsonb_typeof(item->'cipher')='string' AND length(item->>'cipher') BETWEEN 16 AND 4096
          AND item->>'cipher' ~ '^([a-f0-9]{2})+$'))) IS NOT TRUE
        THEN RAISE EXCEPTION 'Proveedor inválido'; END IF;
      seen:=array_append(seen,item->>'provider');
    END LOOP;
    -- Mantener la representación de 010 para un solo motor y Solo reglas.
    RETURN CASE jsonb_array_length(items) WHEN 0 THEN NULL WHEN 1 THEN items->0 ELSE items END;
  END $fn$;
  REVOKE ALL ON FUNCTION catalogo_privado.engine_order(jsonb,jsonb) FROM PUBLIC,anon,authenticated,service_role;

  CREATE FUNCTION catalogo_privado.quality_gaps(f jsonb) RETURNS text[]
    LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $fn$
    -- Solo para cotejar el valor completo. No transformar los datos ni el precio.
    WITH pillars AS (
      SELECT k,n,lower(regexp_replace(regexp_replace(regexp_replace(
        normalize(f->>k,NFKD) COLLATE "C", U&'[\0300-\036F]', '', 'g'),
        '[[:space:]_./–—-]+', ' ', 'g'),
        '^[[:punct:] «»¡¿“”‘’]+|[[:punct:] «»¡¿“”‘’]+$', '', 'g')) AS label
      FROM unnest(ARRAY['name','institution_name','url','slug','category_name','mode','duration']) WITH ORDINALITY AS a(k,n)
    )
    SELECT coalesce(array_agg(k ORDER BY n),'{}'::text[]) FROM pillars
    WHERE (jsonb_typeof(f->k)='string' AND length(btrim(f->>k)) BETWEEN 1 AND 2048
      AND f->>k !~ '[<>[:cntrl:]]' AND label NOT IN (
        '','na','n a','nd','n d','s d','s i','none','null','nan','undefined','nulo','nula',
        'tbd','tbc','unknown','not available','por definir','por confirmar','a confirmar',
        'a definir','por determinar','pendiente','pendiente de confirmacion','sin datos',
        'sin dato','sin informacion','sin definir','sin confirmar','sin especificar',
        'consulta','consultar','a consultar','desconocido','desconocida','otro','otros','sin categoria',
        'sin clasificar','no disponible','no informado','no aplica','no especificado')
      AND CASE k
        WHEN 'url' THEN f->>k ~ '^https://[a-z0-9.-]+[.][a-z]+/[^[:space:]?#]+$'
        WHEN 'slug' THEN f->>k ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
        WHEN 'mode' THEN f->>k ~* '^(en línea|online|virtual|presencial|híbrid[ao]|semipresencial|a distancia)( en vivo)?$'
        WHEN 'duration' THEN f->>k ~* '^[1-9][0-9]{0,2} (horas?( (lectivas|académicas))?|semanas?|mes(es)?|días?)$'
        ELSE f->>k ~ '[[:alpha:]áéíóúñÁÉÍÓÚÑ]' END) IS NOT TRUE
  $fn$;
  REVOKE ALL ON FUNCTION catalogo_privado.quality_gaps(jsonb) FROM PUBLIC,anon,authenticated,service_role;

  -- Solo definiciones de la 010 cotejadas por inventario. Conservar firma, propietario y ACL.
  definition:=pg_get_functiondef('catalogo_privado.guard_editorial()'::regprocedure);
  original:=$old$IF TG_TABLE_NAME='course_state' THEN$old$;
  replacement:=$new$IF TG_TABLE_NAME='course_state' THEN
      -- Activo significa fuente admisible. La decisión requiere calidad aparte.
      SELECT quality_gaps(to_jsonb(c)||NEW.manual||jsonb_build_object(
        'institution_name',i.name,'category_name',k.name))
        INTO STRICT NEW.missing FROM courses c JOIN institutions i ON i.id=c.institution_id
          LEFT JOIN categories k ON k.id=c.category_id WHERE c.id=NEW.course_id;
      IF cardinality(NEW.missing)>0 THEN
        IF TG_OP='UPDATE' AND NEW.quality='complete' AND OLD.quality<>'complete'
          THEN RAISE EXCEPTION 'Pilares pendientes'; END IF;
        IF NEW.quality<>'blocked' THEN NEW.quality:='pending'; END IF;
      ELSIF TG_OP='UPDATE' AND NEW.quality='pending' AND cardinality(OLD.missing)>0 AND NEW.manual<>OLD.manual THEN
        NEW.quality:='complete';
      END IF;$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: guard_editorial()'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$AND (NEW.quality<>'complete' OR EXISTS$old$;
  replacement:=$new$AND ((NEW.quality<>'complete' AND NOT (TG_OP='INSERT' AND NEW.quality='pending' AND cardinality(NEW.missing)>0
            AND EXISTS(SELECT FROM stage_result z WHERE z.capture_id=NEW.capture_id AND z.stage='classified'
              AND z.version=NEW.stage_version AND z.verified AND z.field_sources->>'extractor' IN ('legacy','profile-v1'))))
          OR EXISTS$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: guard_editorial()'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$AND s.active AND s.quality='complete' AND s.capture_id=v.capture_id$old$;
  replacement:=$new$AND s.active AND s.quality='complete' AND quality_gaps(v.snapshot)='{}' AND s.capture_id=v.capture_id$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: guard_editorial()'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.job_key(jsonb)'::regprocedure);
  original:=$old$q->'massFailure')$old$;
  replacement:=$new$q->'massFailure',q->>'extractor')$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: job_key(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.admit_station(jsonb)'::regprocedure);
  original:=$old$AND (st<>'FG2' OR NOT EXISTS$old$;
  replacement:=$new$AND (st='FG3' OR EXISTS(SELECT FROM pair_event pe WHERE pe.institution_id=who AND pe.active
        AND encode(pe.extractor,'hex') IS NOT DISTINCT FROM q->>'extractor'))
      AND (st<>'FG2' OR NOT EXISTS$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: admit_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.attribute_change()'::regprocedure);
  original:=$old$IF NEW.action='source_down' THEN$old$;
  replacement:=$new$IF NEW.action='approve' AND NEW.after_data->>'revision_no'='1'
    AND NEW.actor=sha256(convert_to('fg2-quality-v1','UTF8'))
    AND EXISTS(SELECT FROM course_state s JOIN intake f USING(capture_id)
      JOIN pair_event pe ON pe.institution_id=s.institution_id AND pe.active
      JOIN stage_result z ON z.capture_id=f.capture_id AND z.stage='classified'
      WHERE s.course_id=NEW.course_id AND s.version=1 AND s.manual='{}'
        AND pe.auto_until>clock_timestamp() AND z.field_sources->>'policy'=encode(pe.extractor,'hex')
        AND z.field_sources->>'job'=f.batch::text AND z.field_sources->>'extractor'='profile-v1')
    THEN NEW.actor_role:='FG2';
 ELSIF NEW.action='source_down' THEN$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: attribute_change()'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.run_station(jsonb)'::regprocedure);
  original:=$old$observed bytea:=decode$old$;
  replacement:=$new$attempts jsonb; attempt jsonb; recipe jsonb; normalized jsonb; enriched jsonb;
  signals jsonb; summary text; pillar text; literal text[]; evidence jsonb:='{}'; inferred jsonb:='{}';
  policy pair_event; first_rev revision; round_key uuid; issue text:=q->>'issue';
  observed bytea:=decode$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$  INSERT INTO flow_attempt VALUES(job,att,1,t,response);$old$;
  replacement:=$new$  SELECT * INTO STRICT policy FROM pair_event pe WHERE pe.institution_id=who AND pe.active;
  IF st<>'FG3' AND encode(policy.extractor,'hex') IS DISTINCT FROM q->>'extractor'
    THEN RAISE EXCEPTION 'Perfil discordante'; END IF;
  IF st='FG2' AND response=200 AND issue IS NULL THEN
    IF NOT EXISTS(SELECT FROM pg_timezone_names WHERE name=fields->>'zone')
      OR NOT pg_input_is_valid(coalesce(fields->>'start',''),'date') THEN issue:='date';
    ELSIF (fields->>'start')::date<(t AT TIME ZONE (fields->>'zone'))::date
      OR (fields->>'start')::date::text<>fields->>'start' THEN issue:='date';
    ELSIF quality_gaps(fields||jsonb_build_object('url',url_in,
        'institution_name',(SELECT name FROM institutions WHERE id=who))) && ARRAY['name','url','slug','institution_name']
        THEN issue:='identity';
    ELSIF 'category_name'=ANY(quality_gaps(fields)) OR fields->>'category' IS NULL THEN issue:='classification';
    END IF;
  END IF;
  INSERT INTO flow_attempt VALUES(job,att,1,t,response);
  IF issue IS NOT NULL THEN
    IF response<>200 OR st='FG3' THEN RAISE EXCEPTION 'Incidencia incompatible'; END IF;
    INSERT INTO flow_receipt(batch,item,attempt,station,institution_id,outcome,issue,issue_url)
      VALUES(job,att,1,st,who,'failed',issue,url_in);
    UPDATE flow_batch SET phase='failed' WHERE batch=job;
    UPDATE flow_control SET paused=true,circuit_open=true WHERE station=st;
    RETURN jsonb_build_object('job',job,'status',response,'blocked',issue);
  END IF;$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$    SELECT engine INTO STRICT motor FROM flow_control WHERE station='FG2';$old$;
  replacement:=$new$    SELECT engine INTO STRICT motor FROM flow_control WHERE station='FG2';
    -- Solo se acepta un prefijo en orden. Un resultado incierto siempre es terminal.
    IF trace?'provider' OR trace?'attempts' OR trace->'used'='true' THEN
      IF jsonb_typeof(motor)='object' THEN motor:=jsonb_build_array(motor); END IF;
      attempts:=trace->'attempts';
      IF (jsonb_typeof(motor)='array' AND jsonb_typeof(attempts)='array' AND jsonb_array_length(attempts) BETWEEN 1 AND jsonb_array_length(motor))
        IS NOT TRUE THEN RAISE EXCEPTION 'Procedencia sin intentos'; END IF;
      FOR i IN 0..jsonb_array_length(attempts)-1 LOOP
        attempt:=attempts->i;
        IF (attempt-'result'=(motor->i)-ARRAY['iv','tag','cipher']
          AND CASE WHEN i<jsonb_array_length(attempts)-1 THEN attempt->>'result' IN ('unavailable','rejected','unusable')
            WHEN trace->'used'='true' THEN attempt->>'result'='confirmed'
            ELSE (trace->>'reason'='unconfirmed' AND attempt->>'result'='uncertain') OR
              (attempt->>'result' IN ('unavailable','rejected','unusable') AND trace->>'reason'=attempt->>'result'
                AND i=jsonb_array_length(motor)-1) END)
          IS NOT TRUE THEN RAISE EXCEPTION 'Procedencia fuera de orden'; END IF;
      END LOOP;
      motor:=motor->(jsonb_array_length(attempts)-1);
      trace:=trace-'attempts';
    END IF;$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Motores incompatibles'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$IF (trace='{"used":false,"reason":"no_literal"}'::jsonb$old$;
  replacement:=$new$IF (motor IS NOT NULL AND policy.extractor IS NOT NULL AND NOT is_dmc
       AND (trace='{"used":false,"reason":"conflict"}'::jsonb OR
         (attempts IS NOT NULL AND trace=(motor-ARRAY['iv','tag','cipher'])||
           jsonb_build_object('used',false,'reason',trace->>'reason')))) IS NOT TRUE AND
       (trace='{"used":false,"reason":"no_literal"}'::jsonb$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$    INSERT INTO intake VALUES$old$;
  replacement:=$new$    -- Comparar los bytes de la regla aprobada y las tres salidas sin almacenar
    -- los documentos. Solo Flow da fe de la correspondencia con el HTTP.
    IF policy.extractor IS NOT NULL THEN
      IF (jsonb_typeof(q->'recipe')='string' AND (q->>'recipe') IS JSON ARRAY WITH UNIQUE KEYS
          AND sha256(convert_to(q->>'recipe','UTF8'))=policy.extractor
          AND jsonb_array_length((q->>'recipe')::jsonb)=2 AND (q->>'recipe')::jsonb->>0='profile-v1'
          AND jsonb_typeof(q->'outputs')='array' AND jsonb_array_length(q->'outputs')=3
          AND NOT EXISTS(SELECT FROM generate_series(0,2) n WHERE
            (jsonb_typeof(q->'outputs'->n)='string' AND (q->'outputs'->>n) IS JSON OBJECT WITH UNIQUE KEYS
             AND sha256(convert_to(q->'outputs'->>n,'UTF8'))=decode(q->'stages'->n->>'digest','hex')) IS NOT TRUE))
        IS NOT TRUE THEN RAISE EXCEPTION 'Falta vínculo de extracción'; END IF;
      recipe:=(q->>'recipe')::jsonb->1;
      normalized:=(q->'outputs'->>0)::jsonb;
      enriched:=(q->'outputs'->>1)::jsonb;
      signals:=normalized->'signals';
      IF signals IS NOT NULL THEN
        summary:=signals->>'summary';
        IF (policy.site_type='traditional_ssr' AND jsonb_typeof(signals->'summary')='string'
          AND length(btrim(summary)) BETWEEN 1 AND 1000
          AND starts_with(normalized->>'description_long',summary||' · ')
          AND signals-ARRAY['summary','mode','duration']='{}'
          AND (normalized->>'duration' IS NULL OR normalized->>'mode' IS NULL)) IS NOT TRUE
        THEN RAISE EXCEPTION 'Resumen no acreditado'; END IF;
        FOREACH pillar IN ARRAY ARRAY['mode','duration'] LOOP
          IF (CASE WHEN normalized->>pillar IS NULL THEN signals->>pillar IN ('absent','conflict')
            ELSE signals->>pillar='valid' END) IS NOT TRUE THEN RAISE EXCEPTION 'Estado del pilar incompatible'; END IF;
          IF signals->>pillar<>'absent' OR summary ~* '\m(no|sin|excepto|antes|hasta|máximo|mínimo)\M'
            OR (pillar='duration' AND summary ~ '[0-9]\s*([.,–-]|a)\s*[0-9]') THEN CONTINUE; END IF;
          SELECT array_agg(m[1]) INTO literal FROM regexp_matches(summary,CASE pillar
            WHEN 'duration' THEN '(?<![[:alnum:]])[1-9][0-9]{0,2} (?:horas?(?: (?:lectivas|académicas))?|semanas?|mes(?:es)?|días?)(?![[:alnum:]])'
            ELSE '(?<![[:alnum:]])(?:en línea|online|virtual|presencial|híbrid[oa]|semipresencial|a distancia)(?: en vivo)?(?![[:alnum:]])'
            END,'gi') m;
          IF cardinality(literal)=1 THEN evidence:=evidence||jsonb_build_object(pillar,literal[1]); END IF;
        END LOOP;
        IF motor IS NOT NULL AND evidence<>'{}' THEN
          IF trace->'used'='true' THEN
            FOREACH pillar IN ARRAY ARRAY['mode','duration'] LOOP
              IF (trace->>pillar)::boolean THEN
                IF NOT evidence ? pillar OR fields->>pillar IS DISTINCT FROM evidence->>pillar
                  THEN RAISE EXCEPTION 'Literal no acreditado'; END IF;
                inferred:=inferred||jsonb_build_object(pillar,evidence->>pillar);
              END IF;
            END LOOP;
          ELSIF attempts IS NULL OR trace->'used' IS DISTINCT FROM 'false' THEN RAISE EXCEPTION 'Falta resultado del motor'; END IF;
        ELSIF motor IS NOT NULL AND trace->>'reason' IS DISTINCT FROM
          (CASE WHEN signals->>'duration'='conflict' OR signals->>'mode'='conflict' THEN 'conflict' ELSE 'no_literal' END)
          THEN RAISE EXCEPTION 'Motivo de omisión incompatible'; END IF;
      ELSIF trace<>'{"used":false}'::jsonb OR
        (policy.site_type='traditional_ssr' AND (normalized->>'duration' IS NULL OR normalized->>'mode' IS NULL))
        THEN RAISE EXCEPTION 'Extracción sin evidencia'; END IF;
      IF (recipe->>'institution'=who::text AND recipe->>'url'=url_in
        AND recipe#>>'{reader,type}'=policy.site_type
        AND recipe#>>'{reader,format}'=CASE policy.site_type WHEN 'traditional_ssr' THEN 'facts'
          WHEN 'spa_js_heavy' THEN 'course-faq' WHEN 'ecommerce' THEN 'product-v1' END
        AND (policy.site_type='ecommerce')=is_dmc
        AND normalized->'offers'='null'
        AND normalized->'dmc' IS NOT DISTINCT FROM facts
        AND enriched=(normalized-ARRAY['offers','dmc','signals'])||inferred||'{"price_pen":null,"price_status":"consultar"}'::jsonb
        AND fields=(q->'outputs'->>2)::jsonb AND fields=enriched||jsonb_build_object(
          'course',recipe->>'course','slug',recipe->>'slug','edition',recipe->>'edition',
          'category',recipe->>'category','category_name',btrim(recipe->>'category_name'),
          'authority',btrim(recipe->>'authority'),'zone',btrim(recipe->>'zone'),'course_type','course')
        AND normalized-ARRAY['name','mode','duration','description_long','start','offers','dmc','signals']='{}'
        AND normalized ?& ARRAY['name','mode','duration','start'])
        IS NOT TRUE THEN RAISE EXCEPTION 'Valor sin evidencia'; END IF;
    END IF;
    INSERT INTO intake VALUES$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'origin',url_in,'inference',trace)$old$;
  replacement:=$new$'origin',url_in,'inference',CASE WHEN attempts IS NULL THEN trace
              ELSE trace||jsonb_build_object('attempts',attempts) END,
            'extractor',CASE WHEN policy.extractor IS NOT NULL THEN 'profile-v1' ELSE 'legacy' END,
            'policy',encode(policy.extractor,'hex'),'job',job,'authorization',policy.order_id,
            'fields',jsonb_build_object('name','capture','institution','pair','url','proposal','slug','order',
              'category','order','start','capture',
              'mode',CASE WHEN signals->>'mode'='conflict' THEN 'conflict'
                WHEN evidence ? 'mode' AND attempts IS NOT NULL AND trace->'used'='false' THEN trace->>'reason'
                WHEN evidence ? 'mode' AND trace->'used'='true' AND fields->>'mode' IS NULL THEN 'abstained'
                WHEN fields->>'mode' IS NULL THEN 'missing' WHEN trace->>'mode'='true' THEN 'literal' ELSE 'capture' END,
              'duration',CASE WHEN signals->>'duration'='conflict' THEN 'conflict'
                WHEN evidence ? 'duration' AND attempts IS NOT NULL AND trace->'used'='false' THEN trace->>'reason'
                WHEN evidence ? 'duration' AND trace->'used'='true' AND fields->>'duration' IS NULL THEN 'abstained'
                WHEN fields->>'duration' IS NULL THEN 'missing' WHEN trace->>'duration'='true' THEN 'literal' ELSE 'capture' END))$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$AND z.field_sources=jsonb_build_object('inference',$old$;
  replacement:=$new$AND z.field_sources=jsonb_build_object(
            'extractor',CASE WHEN policy.extractor IS NOT NULL THEN 'profile-v1' ELSE 'legacy' END,
            'policy',encode(policy.extractor,'hex'),'job',f.batch,'authorization',policy.order_id,
            'fields',jsonb_build_object('name','capture','institution','pair','url','proposal','slug','order',
              'category','order','start','capture','mode','missing','duration','capture'),
            'inference',$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'Captura FG2',t);$old$;
  replacement:=$new$'Captura FG2',t) RETURNING * INTO STRICT first_rev;
    IF policy.auto_until>clock_timestamp() AND policy.extractor IS NOT NULL AND quality_gaps(first_rev.snapshot)='{}' THEN
      INSERT INTO observation(round_id,batch,item,attempt,purpose,actor,source_id,course_id,edition_id,revision_no,
        digest,url,observed_at,valid_until,status,matched,observed_date,observed_digest)
        VALUES(gen_random_uuid(),job,att,1,'initial',actor,src,course,edition_no,1,
          first_rev.digest,url_in,t,deadline,200,true,start_on,observed)
        RETURNING round_id INTO STRICT round_key;
      INSERT INTO decision VALUES(gen_random_uuid(),course,edition_no,1,first_rev.digest,round_key,'approve',NULL,
        sha256(convert_to('fg2-quality-v1','UTF8')),'FG2 · siete pilares y fecha acreditados · profile-v1',t,
        least(policy.auto_until,deadline,(start_on+1)::timestamp AT TIME ZONE (fields->>'zone')));
      IF NOT evidence_current(edition_no) THEN RAISE EXCEPTION 'Evidencia FG2 incompleta'; END IF;
    END IF;$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: run_station(jsonb)'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  -- Se conserva el mismo bloqueo de admisión y la prohibición de sustituir un motor en vuelo.
  original:=substring(definition FROM position('      patch:=NULLIF(args->''sealed''' IN definition)
    FOR position('      UPDATE flow_control SET engine=patch' IN definition)
        -position('      patch:=NULLIF(args->''sealed''' IN definition));
  replacement:=$new$      SELECT engine_order(k.engine,args) INTO STRICT patch FROM flow_control k
        WHERE k.station='FG2' AND coalesce(extract(epoch FROM k.configured_at)::text,'0')=args->>'generation';
$new$;
  IF original NOT LIKE '%Proveedor inválido%' THEN RAISE EXCEPTION 'Selección incompatible'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$coalesce('engine/'||(patch->>'provider')||'/'||(patch->>'model'),'engine/rules')$old$;
  replacement:=$new$'engine/'||(args->>'change')||coalesce('/'||(args->>'provider'),'')||' → '||
        coalesce((SELECT string_agg((x->>'provider')||'/'||(x->>'model'),' > ' ORDER BY pos)
          FROM jsonb_array_elements(CASE jsonb_typeof(patch) WHEN 'object' THEN jsonb_build_array(patch)
            ELSE patch END) WITH ORDINALITY AS entry(x,pos)),'rules')$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Auditoría incompatible'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'institutions',(SELECT coalesce(jsonb_agg(jsonb_build_object('name',name$old$;
  replacement:=$new$'issues',(SELECT coalesce(jsonb_agg(jsonb_build_object('institution',i.name,'reason',r.issue,'source',r.issue_url)
          ORDER BY r.recorded_at DESC),'[]') FROM flow_receipt r JOIN institutions i ON i.id=r.institution_id
          WHERE i.is_active AND r.issue IS NOT NULL),
      'institutions',(SELECT coalesce(jsonb_agg(jsonb_build_object('name',name$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: panel_command(text,text)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'current_values',v.snapshot$old$;
  replacement:=$new$'missing',s.missing,'current_values',v.snapshot$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: panel_command(text,text)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$'author',member_label(l.actor)$old$;
  replacement:=$new$'author',CASE WHEN l.actor_role='FG2' THEN 'Harvester' ELSE member_label(l.actor) END$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: panel_command(text,text)'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  definition:=pg_get_functiondef('catalogo_privado.edition_cut(uuid,bytea)'::regprocedure);
  original:=$old$'origin',ctx->>'origin',$old$;
  replacement:=$new$'origin',ctx->>'origin','type',ctx#>>'{profile,site_type}',$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: edition_cut(uuid,bytea)'; END IF;
  definition:=replace(definition,original,replacement);
  original:=$old$ ctx:=pair_context(inst);$old$;
  replacement:=$new$ IF EXISTS(SELECT FROM pair_event a JOIN pair_event z ON z.previous_id=a.order_id
            WHERE a.institution_id=inst AND a.active AND NOT z.active AND a.pair_hash=pair) THEN
   RETURN jsonb_build_object('origin',(SELECT origin FROM pair_event WHERE institution_id=inst AND active),
      'type',(SELECT site_type FROM pair_event WHERE institution_id=inst AND active),
      'generation',((SELECT count(*) FROM editorial_log)+(SELECT count(*) FROM observation)+1)::text,'rows','[]'::jsonb);
 END IF;
 ctx:=pair_context(inst);$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Definición incompatible: edition_cut(uuid,bytea)'; END IF;
  definition:=replace(definition,original,replacement);
  EXECUTE definition;

  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261229214053'::text AS version;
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
  IF actual IS DISTINCT FROM 'b31566ac1f1e60fcd3d3d732dee7560ed6ceb3df42dcdf99acda41352634536b' THEN RAISE EXCEPTION 'Inventario 011 %',actual; END IF;
END
$certificacion$;
