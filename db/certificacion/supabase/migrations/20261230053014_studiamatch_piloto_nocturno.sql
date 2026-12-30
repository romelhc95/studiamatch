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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='b7bc5a8a0d76b25ac767a99ac43ad53c2c8c098852443b6deae12a16c613e4c8' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611')
       AND right(statements[1],15)=('$certifica'||'cion$') THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 013 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  -- El custodio de instalación no concede login ni acceso de aplicación.
  IF EXISTS(SELECT FROM catalogo_privado.pair_event) OR EXISTS(SELECT FROM catalogo_privado.flow_batch)
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
         ON i.id=p.institution_id WHERE NOT i.is_active AND NOT p.is_active)<>28
  THEN RAISE EXCEPTION 'Se requiere el piloto sin iniciar'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pilot_order) THEN RAISE EXCEPTION 'Órdenes existentes'; END IF;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  GRANT CREATE ON SCHEMA catalogo_privado TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  ALTER TABLE admin_privado.https_keys DROP CONSTRAINT https_keys_scope_check,
    ADD CHECK(scope IN ('enrol','panel','flow','site','approve','night'));
  CREATE FUNCTION catalogo_privado.night_auth(body text,signature text) RETURNS jsonb
    LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $auth$
    SELECT catalogo_privado.https_authorize('night',body,signature)
  $auth$;
  REVOKE ALL ON FUNCTION catalogo_privado.night_auth(text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.night_auth(text,text) TO sm_catalog_owner;
  CREATE FUNCTION catalogo_privado.night_principals(subject bytea, needed timestamptz) RETURNS jsonb
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,admin_privado,pg_temp AS $fn$
  DECLARE gen text; result jsonb;
  BEGIN
    LOCK TABLE memberships,order_keys IN SHARE MODE;
    SELECT coalesce(generation::text,'legacy') INTO STRICT gen FROM memberships
      WHERE active AND role='admin' AND account_status='ready' AND sha256(convert_to(user_id::text,'UTF8'))=subject;
    SELECT jsonb_object_agg(purpose,encode(principal,'hex')) INTO result FROM order_keys
      WHERE expires>needed AND principal<>subject;
    IF (result ?& ARRAY['operator','verifier']) IS NOT TRUE THEN RAISE EXCEPTION 'Faltan operadores'; END IF;
    IF (SELECT count(*) FROM https_keys WHERE scope IN ('night','flow','approve','panel')
        AND starts<=clock_timestamp() AND expires>needed)<>4
       OR EXISTS(SELECT FROM order_keys o JOIN https_keys h ON h.k=o.k)
       THEN RAISE EXCEPTION 'Transporte insuficiente o compartido'; END IF;
    RETURN result||jsonb_build_object('generation',gen);
  END $fn$;
  REVOKE ALL ON FUNCTION catalogo_privado.night_principals(bytea,timestamptz) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION catalogo_privado.night_principals(bytea,timestamptz) TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  REVOKE CREATE ON SCHEMA catalogo_privado FROM sm_admin_reader;
  SET LOCAL ROLE NONE;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;

  -- Un único expediente. La instalación no crea una reserva ni una autorización.
  CREATE TABLE catalogo_privado.pilot_night (
    singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
    digest text UNIQUE NOT NULL CHECK(digest ~ '^[a-f0-9]{64}$'), target text NOT NULL,
    cases jsonb NOT NULL CHECK(jsonb_array_length(cases)=3), human bytea NOT NULL, principals jsonb NOT NULL,
    prepared timestamptz NOT NULL DEFAULT clock_timestamp(), planned timestamptz NOT NULL,
    mode text CHECK(mode IN ('now','night')), starts timestamptz, ends timestamptz,
    authorized timestamptz, reason text, request uuid UNIQUE, proof text,
    revoked timestamptz, revoke_reason text, revoke_request uuid UNIQUE, revoked_by bytea,
    CHECK(mode IS NULL OR (authorized IS NOT NULL AND request IS NOT NULL AND reason IS NOT NULL AND
      proof IS NOT NULL AND starts>=authorized AND ends=starts+interval '4 hours')),
    CHECK(revoked IS NULL OR (revoke_reason IS NOT NULL AND revoke_request IS NOT NULL AND revoked_by IS NOT NULL))
  );
  ALTER TABLE pilot_night ENABLE ROW LEVEL SECURITY;
  ALTER TABLE pilot_night FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON pilot_night FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY night_read ON pilot_night FOR SELECT TO sm_catalog_owner USING(true);
  CREATE POLICY night_setup ON pilot_night FOR INSERT TO sm_catalog_owner WITH CHECK(session_user='postgres');
  CREATE POLICY night_control ON pilot_night FOR UPDATE TO sm_catalog_owner USING(true) WITH CHECK(true);
  ALTER TABLE pilot_order ADD COLUMN night text REFERENCES pilot_night(digest);
  SELECT conname INTO STRICT original FROM pg_constraint WHERE conrelid='pilot_order'::regclass
    AND contype='c' AND pg_get_constraintdef(oid) LIKE '%transaction_id%';
  EXECUTE format('ALTER TABLE pilot_order DROP CONSTRAINT %I',original);
  ALTER TABLE pilot_order ADD CHECK(
    (night IS NULL OR (confirmed IS NULL AND panel_request IS NULL AND reason IS NULL AND role_proof IS NULL)) AND
    (consumed IS NULL OR ((night IS NOT NULL OR (confirmed IS NOT NULL AND consumed>=confirmed))
      AND consumed>=proposed AND consumed<expires AND transaction_id IS NOT NULL)));
  ALTER POLICY orders_advance ON pilot_order WITH CHECK(confirmed IS NOT NULL OR night IS NOT NULL);
  CREATE UNIQUE INDEX one_night_step ON pilot_order(institution,operation) WHERE night IS NOT NULL AND operation<>'disable';

  CREATE FUNCTION catalogo_privado.night_prepare(doc jsonb) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE subject bytea:=decode(doc->>'human','hex'); items jsonb:=doc->'cases'; ids jsonb;
    next_at timestamptz; t timestamptz; dest text:=order_target(); item jsonb; typ text; base text;
    seen text[]:='{}'; expected_url text;
  BEGIN
    PERFORM pg_advisory_xact_lock(28031407);
    IF session_user<>'postgres' OR (doc->>'target'=dest AND doc-ARRAY['target','human','cases']='{}'
      AND jsonb_array_length(items)=3 AND octet_length(subject)=32) IS NOT TRUE
      OR EXISTS(SELECT FROM pilot_order) OR EXISTS(SELECT FROM pair_event) OR EXISTS(SELECT FROM flow_batch)
      OR EXISTS(SELECT FROM flow_control WHERE maintenance OR local_minute IS NOT NULL)
    THEN RAISE EXCEPTION 'Destino o piloto incompatible'; END IF;
    ids:=night_principals(subject,clock_timestamp());
    FOR item IN SELECT value FROM jsonb_array_elements(items) LOOP
      IF (item-ARRAY['institution','pair','extractor','recipe']='{}'
          AND (item->>'recipe') IS JSON ARRAY WITH UNIQUE KEYS AND (item->>'recipe')::jsonb->>0='profile-v1'
          AND jsonb_array_length((item->>'recipe')::jsonb)=2
          AND item->>'extractor'=encode(sha256(convert_to(item->>'recipe','UTF8')),'hex')) IS NOT TRUE
        THEN RAISE EXCEPTION 'Receta desconocida'; END IF;
      item:=(item-'recipe')||jsonb_build_object('rule',(item->>'recipe')::jsonb->1);
      SELECT p.site_type,substring(i.website_url FROM '^https://[^/]+') INTO STRICT typ,base
      FROM institutions i JOIN institution_profiles p ON p.institution_id=i.id
      WHERE i.id::text=item->>'institution' AND NOT i.is_active AND NOT p.is_active AND
        encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex')=item->>'pair';
      expected_url:=CASE typ WHEN 'ecommerce' THEN 'https://dmc.pe/producto/curso-mlops-llmops'
        WHEN 'spa_js_heavy' THEN 'https://www.datapath.ai/rutas/bootcamp-data-engineer'
        WHEN 'traditional_ssr' THEN 'https://posgrado.utec.edu.pe/cursos/programa-en-python' END;
      IF (NOT typ=ANY(seen) AND item-ARRAY['institution','pair','extractor','rule']='{}'
        AND item->>'extractor' ~ '^[a-f0-9]{64}$' AND item#>>'{rule,institution}'=item->>'institution'
        AND item#>>'{rule,reader,type}'=typ AND item#>>'{rule,url}'=expected_url
        AND item#>>'{rule,category_name}'=CASE typ WHEN 'ecommerce' THEN 'Inteligencia artificial'
             WHEN 'spa_js_heavy' THEN 'Ingeniería de datos' ELSE 'Programación' END
        AND item#>>'{rule,zone}'='America/Lima' AND starts_with(expected_url,base||'/')) IS NOT TRUE
      THEN RAISE EXCEPTION 'Ficha no permitida'; END IF;
      seen:=array_append(seen,typ);
    END LOOP;
    t:=clock_timestamp();
    next_at:=(date_trunc('day',t AT TIME ZONE 'America/Lima')+interval '1 hour') AT TIME ZONE 'America/Lima';
    IF next_at<=t THEN next_at:=next_at+interval '24 hours'; END IF;
    INSERT INTO pilot_night(digest,target,cases,human,principals,planned) VALUES(
      encode(sha256(convert_to(jsonb_build_array('night-014',doc,ids,extract(epoch FROM next_at))::text,'UTF8')),'hex'),
      dest,items,subject,ids,next_at);
  END $fn$;

  CREATE FUNCTION catalogo_privado.night_status(subject bytea) RETURNS jsonb LANGUAGE sql VOLATILE
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
    SELECT jsonb_build_object('digest',n.digest,'planned',planned,'starts',starts,'ends',ends,'mode',mode,
      'state',CASE WHEN (SELECT count(*) FROM pilot_order WHERE night=n.digest AND operation='disable' AND consumed IS NOT NULL)=3 THEN 'closed'
        WHEN revoked IS NOT NULL THEN 'revoked' WHEN mode IS NULL THEN CASE WHEN clock_timestamp()<planned THEN 'ready' ELSE 'immediate' END
        WHEN clock_timestamp()<starts THEN 'waiting' WHEN clock_timestamp()>=ends THEN 'expired' ELSE 'running' END,
      'urls',(SELECT jsonb_agg((value->>'recipe')::jsonb#>>'{1,url}') FROM jsonb_array_elements(cases)),
      'active',(SELECT count(*) FROM institutions WHERE is_active),
      'steps',(SELECT count(*) FROM pilot_order WHERE night=n.digest AND consumed IS NOT NULL))
    FROM pilot_night n WHERE human=subject
  $fn$;

  CREATE FUNCTION catalogo_privado.night_control(subject bytea, args jsonb, req uuid, token text) RETURNS jsonb LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE n pilot_night; op text:=args->>'mode'; why text:=btrim(args->>'reason'); t timestamptz; start_at timestamptz;
  BEGIN
    IF (args-ARRAY['action','digest','mode','reason']='{}' AND op IN ('now','night','revoke') AND
        jsonb_typeof(args->'reason')='string' AND length(why) BETWEEN 8 AND 500 AND why !~ '[[:cntrl:]@]') IS NOT TRUE
    THEN RAISE insufficient_privilege; END IF;
    SELECT * INTO STRICT n FROM pilot_night WHERE digest=args->>'digest' AND human=subject AND revoked IS NULL FOR UPDATE;
    IF op='revoke' THEN
      IF n.request IS NULL OR night_status(subject)->>'state' NOT IN ('waiting','running') THEN RAISE insufficient_privilege; END IF;
      UPDATE pilot_night SET revoked=clock_timestamp(),revoke_reason=why,revoke_request=req,revoked_by=subject;
    ELSE
      IF n.mode IS NOT NULL OR n.target<>order_target()
        OR EXISTS(SELECT FROM flow_control WHERE maintenance OR local_minute IS NOT NULL)
        OR EXISTS(SELECT FROM pilot_order) THEN RAISE insufficient_privilege; END IF;
      t:=clock_timestamp();
      IF op='night' AND t>=n.planned THEN RAISE EXCEPTION 'Ventana vencida'; END IF;
      start_at:=CASE WHEN op='now' THEN t ELSE n.planned END;
      IF n.principals IS DISTINCT FROM night_principals(subject,start_at+interval '4 hours 10 minutes')
        THEN RAISE insufficient_privilege; END IF;
      UPDATE pilot_night SET mode=op,authorized=t,starts=start_at,ends=start_at+interval '4 hours',
        reason=why,request=req,proof=token;
    END IF;
    RETURN jsonb_build_object('event',req,'committed',true);
  END $fn$;

  -- Releer bajo bloqueo al proponer, consumir y registrar el resultado. Cierre
  -- compensatorio exclusivamente sobre la misma alta y con pruebas nuevas.
  CREATE FUNCTION catalogo_privado.check_night(x pilot_order) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE n pilot_night; item jsonb; prev text; t timestamptz;
  BEGIN
    SELECT * INTO STRICT n FROM pilot_night WHERE digest=x.night FOR UPDATE;
    SELECT value INTO STRICT item FROM jsonb_array_elements(n.cases) WHERE value->>'institution'=x.institution::text;
    PERFORM check_order(x);
    t:=clock_timestamp();
    IF (n.request IS NOT NULL AND n.target=x.target AND n.human=x.human AND n.principals=x.principals
        AND item->>'pair'=x.pair_hash AND item->>'extractor'=x.rule_hash
        AND t>=n.starts AND t<x.expires AND x.horizon=date_trunc('second',n.ends)) IS NOT TRUE
    THEN RAISE EXCEPTION 'Orden ajena al plan'; END IF;
    IF x.operation='disable' THEN
      IF NOT EXISTS(SELECT FROM pilot_order z WHERE z.night=n.digest AND z.institution=x.institution
        AND z.operation='enable' AND z.consumed IS NOT NULL) THEN RAISE insufficient_privilege; END IF;
      RETURN;
    END IF;
    IF EXISTS(SELECT FROM pilot_order z WHERE z.night=n.digest AND z.institution=x.institution AND z.operation='disable')
      OR n.revoked IS NOT NULL OR t>=n.ends OR x.expires>n.ends OR
      EXISTS(SELECT FROM flow_control WHERE maintenance OR local_minute IS NOT NULL)
    THEN RAISE EXCEPTION 'Plan detenido'; END IF;
    IF x.operation='enable' THEN
      IF t+interval '5 minutes'>=n.ends OR EXISTS(SELECT FROM institutions WHERE is_active)
        OR EXISTS(SELECT FROM jsonb_array_elements(n.cases) WITH ORDINALITY AS a(v,idx)
          WHERE idx<(SELECT ord FROM jsonb_array_elements(n.cases) WITH ORDINALITY AS b(w,ord) WHERE w=item)
          AND NOT EXISTS(SELECT FROM pilot_order z JOIN pair_event e ON e.order_id=z.ref AND NOT e.active
            WHERE z.night=n.digest AND z.operation='disable' AND z.institution::text=v->>'institution'
              AND z.consumed IS NOT NULL AND e.approval_hash=z.fingerprint))
        OR EXISTS(
        SELECT FROM pilot_order z WHERE z.night=n.digest AND z.ref<>x.ref AND z.consumed IS NULL)
      THEN RAISE EXCEPTION 'Conciliar primero'; END IF;
    ELSE
      IF NOT EXISTS(SELECT FROM institutions WHERE id=x.institution AND is_active) THEN RAISE insufficient_privilege; END IF;
      prev:=CASE x.operation WHEN 'FG1' THEN 'enable' WHEN 'origin' THEN 'FG1' WHEN 'FG2' THEN 'origin' WHEN 'FG3' THEN 'FG2' END;
      IF NOT EXISTS(SELECT FROM pilot_order z WHERE z.night=n.digest AND z.institution=x.institution AND
        z.operation=prev AND z.consumed IS NOT NULL AND
        CASE prev WHEN 'enable' THEN EXISTS(SELECT FROM pair_event WHERE order_id=z.ref AND active AND approval_hash=z.fingerprint)
         WHEN 'origin' THEN EXISTS(SELECT FROM source_proposal WHERE approval_id=z.ref AND approved_by=z.human AND valid_until>=x.expires)
         ELSE EXISTS(SELECT FROM flow_batch b JOIN flow_receipt r USING(batch,station,institution_id)
           WHERE b.batch=z.ref AND b.phase='done' AND r.outcome='recorded') END)
      THEN RAISE EXCEPTION 'Falta efecto anterior'; END IF;
    END IF;
  END $fn$;

  CREATE FUNCTION catalogo_privado.bind_night() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE cmd jsonb;
  BEGIN
    IF TG_OP='INSERT' THEN
      NEW.night:=nullif(current_setting('sm.night',true),'');
      IF NEW.night IS NULL THEN
        IF EXISTS(SELECT FROM pilot_night) THEN RAISE EXCEPTION 'Existe reserva exclusiva'; END IF;
        RETURN NEW;
      END IF;
      cmd:=current_setting('sm.command')::jsonb;
      IF NEW.operation='FG3' AND (cmd#>'{order,massFailure}') IS DISTINCT FROM 'false'::jsonb
        THEN RAISE EXCEPTION 'Monitor fuera de alcance'; END IF;
      IF NEW.operation IN ('FG1','FG2') AND NOT EXISTS(SELECT FROM pilot_night n,
          jsonb_array_elements(n.cases) a WHERE n.digest=NEW.night AND a->>'institution'=NEW.institution::text
          AND (a->>'recipe')::jsonb->1=cmd->'rule' AND cmd#>>'{order,extractor}'=a->>'extractor')
      THEN RAISE EXCEPTION 'Receta discordante'; END IF;
    END IF;
    IF NEW.night IS NOT NULL THEN
      IF NEW.confirmed IS NOT NULL THEN RAISE insufficient_privilege; END IF;
      PERFORM check_night(NEW);
    END IF;
    RETURN NEW;
  END $fn$;
  CREATE TRIGGER bind_night BEFORE INSERT OR UPDATE ON pilot_order FOR EACH ROW EXECUTE FUNCTION bind_night();

  CREATE FUNCTION catalogo_privado.night_batch() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE x pilot_order;
  BEGIN
    SELECT * INTO x FROM pilot_order WHERE ref=NEW.batch AND night IS NOT NULL;
    IF FOUND THEN PERFORM check_night(x); END IF;
    RETURN NEW;
  END $fn$;
  CREATE TRIGGER night_batch BEFORE INSERT ON flow_receipt FOR EACH ROW EXECUTE FUNCTION night_batch();
  REVOKE ALL ON FUNCTION night_prepare(jsonb),night_status(bytea),night_control(bytea,jsonb,uuid,text),
    check_night(pilot_order),bind_night(),night_batch() FROM PUBLIC,anon,authenticated,service_role;

  -- El custodio de ejecución no recibe acceso PG, claves de firma ni privilegios
  -- de instalación. Las dos pruebas siguen siendo obligatorias incluso para cerrar.
  CREATE FUNCTION catalogo_privado.night_channel() RETURNS boolean LANGUAGE sql STABLE
    SET search_path=pg_catalog,pg_temp AS $chan$
    SELECT session_user='authenticator' AND current_setting('role')='anon'
      AND current_setting('request.path',true)='/rpc/sm_night'
      AND current_setting('sm.night',true) ~ '^[0-9a-f]{64}$'
  $chan$;
  REVOKE ALL ON FUNCTION night_channel() FROM PUBLIC,anon,authenticated,service_role;
  -- El dominio de la prueba incluye el consentimiento, no solo sus bytes de trabajo.
  definition:=pg_get_functiondef('catalogo_privado.propose_order(text,jsonb)'::regprocedure);
  original:=$old$session_user='postgres' AND raw IS JSON OBJECT$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Emisor incompatible'; END IF;
  definition:=replace(definition,original,$new$(session_user='postgres' OR night_channel()) AND raw IS JSON OBJECT$new$);
  original:=$old$order_proof(target||chr(10)||encode(pin,'hex'),signatures,subject)$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Propuesta incompatible'; END IF;
  definition:=replace(definition,original,$new$order_proof(target||chr(10)||encode(pin,'hex')||
      coalesce(chr(10)||'night-014/'||nullif(current_setting('sm.night',true),''),''),signatures,subject)$new$);
  original:=$old$x.consumed IS NULL AND x.expires>clock_timestamp()$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Reserva incompatible'; END IF;
  EXECUTE replace(definition,original,$new$x.consumed IS NULL AND x.expires>clock_timestamp()
      AND (op<>'disable' OR x.night IS NULL OR x.operation='disable')$new$);

  definition:=pg_get_functiondef('catalogo_privado.check_order(catalogo_privado.pilot_order)'::regprocedure);
  original:=$old$encode(x.fingerprint,'hex'),x.proofs$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Comprobante incompatible'; END IF;
  EXECUTE replace(definition,original,$new$encode(x.fingerprint,'hex')||coalesce(chr(10)||'night-014/'||x.night,''),x.proofs$new$);
  definition:=pg_get_functiondef('catalogo_privado.claim_order(text,text)'::regprocedure);
  original:=$old$AND confirmed IS NOT NULL AND consumed IS NULL$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Consumo incompatible'; END IF;
  EXECUTE replace(definition,original,$new$AND (confirmed IS NOT NULL OR night IS NOT NULL) AND consumed IS NULL$new$);

  definition:=pg_get_functiondef('catalogo_privado.order_inbox(bytea)'::regprocedure);
  EXECUTE replace(definition,'WHERE x.human=subject','WHERE x.human=subject AND x.night IS NULL');
  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:=$old$ELSIF op='manage' AND args->>'action'='confirm_order' THEN$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Panel incompatible'; END IF;
  definition:=replace(definition,original,$new$ELSIF op='manage' AND args->>'action'='night' THEN
    IF business IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
    result:=night_control(who,args,request,q->>'roleProof');
  ELSIF op='manage' AND args->>'action'='confirm_order' THEN$new$);
  original:=$old$'orders',order_inbox(who)$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Estado incompatible'; END IF;
  EXECUTE replace(definition,original,$new$'orders',order_inbox(who),'night',night_status(who)$new$);


  definition:=pg_get_functiondef('catalogo_privado.authorized_job(jsonb)'::regprocedure);
  original:=$old$  PERFORM check_running(b);$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Admisión incompatible'; END IF;
  EXECUTE replace(definition,original,$new$  PERFORM check_running(b);
  PERFORM check_night(x) FROM pilot_order x WHERE x.ref=b.batch AND x.night IS NOT NULL;$new$);
  -- Lectura privada para reconstruir el siguiente paso. La prueba de FG3 solo
  -- nace de una decisión del propio lote y del 200 inicial exacto de FG2.
  CREATE FUNCTION catalogo_privado.night_read(pin text) RETURNS jsonb LANGUAGE sql SECURITY DEFINER
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
    SELECT night_status(n.human)||jsonb_build_object('target',n.target,'human',encode(n.human,'hex'),
      'operator',n.principals->>'operator','verifier',n.principals->>'verifier','cases',n.cases,
      'history',coalesce((SELECT jsonb_agg(jsonb_build_object(
        'ref',x.ref,'action',x.operation,'institution',x.institution,'digest',encode(x.fingerprint,'hex'),
        'consumed',x.consumed,'expires',x.expires,'source',s.source_id,'grant',g.binding,
        'recorded',x.consumed IS NOT NULL AND CASE
          WHEN x.operation IN ('enable','disable') THEN EXISTS(SELECT FROM pair_event e
            WHERE e.order_id=x.ref AND e.approval_hash=x.fingerprint AND e.active=(x.operation='enable'))
          WHEN x.operation='origin' THEN EXISTS(SELECT FROM source_proposal p WHERE p.approval_id=x.ref
            AND p.approved_by=x.human AND p.detail_url=x.address)
          ELSE b.phase='done' AND r.outcome='recorded' AND (x.operation<>'FG3' OR EXISTS(
            SELECT FROM observation o WHERE o.batch=x.ref AND o.round_id=r.round_id AND o.purpose='monitor'
              AND o.url=x.address)) END) ORDER BY x.proposed,x.ref)
        FROM pilot_order x LEFT JOIN flow_batch b ON b.batch=x.ref AND b.institution_id=x.institution AND b.station=x.operation
        LEFT JOIN flow_receipt r ON r.batch=b.batch LEFT JOIN source_proposal s ON s.batch=r.batch AND s.item=r.item
        LEFT JOIN LATERAL (
          SELECT jsonb_build_object('id',d.course_id,'edition',d.edition_id::text,'revision',d.revision_no,
            'url',o.url,'start',e.starts,'zone',e.zone,
            'initial',jsonb_build_object('round',o.round_id,'capture',f.capture_id,'rawHash',encode(f.raw_hash,'hex'),
              'http',o.status,'at',extract(epoch FROM o.observed_at)*1000000,'until',extract(epoch FROM o.valid_until)*1000000),
            'decision',jsonb_build_object('approval',d.request_id,'round',d.round_id,'digest',encode(d.digest,'hex'),
              'publication','approved','at',extract(epoch FROM d.decided_at)*1000000,'until',extract(epoch FROM d.valid_until)*1000000)
          ) AS binding FROM decision d JOIN edition e USING(course_id,edition_id)
          JOIN observation o USING(course_id,edition_id,revision_no,digest,round_id)
          JOIN revision v USING(course_id,edition_id,revision_no,digest)
          JOIN intake f ON f.capture_id=v.capture_id AND f.source_id=o.source_id AND f.url=o.url
          WHERE x.operation='FG2' AND o.batch=x.ref AND f.batch=x.ref AND o.url=x.address
            AND d.action='approve' AND d.request_id=agreed(d.edition_id) AND evidence_current(d.edition_id)
            AND o.purpose='initial' AND o.status=200 AND o.matched AND NOT o.mass_failure AND NOT o.source_down
            AND o.observed_digest=f.raw_hash AND o.observed_date=e.starts AND o.observed_at=f.captured_at
            AND o.observed_at<=v.recorded_at AND v.recorded_at<=d.decided_at
        ) g ON true WHERE x.night=n.digest),'[]'::jsonb))
    FROM pilot_night n WHERE n.digest=pin AND n.target=order_target()
      AND ((session_user='postgres' AND current_setting('transaction_read_only')='on') OR night_channel())
  $fn$;
  REVOKE ALL ON FUNCTION night_read(text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION night_read(text) TO postgres;
  ALTER POLICY orders_submit ON pilot_order WITH CHECK(session_user='postgres' OR
    (night_channel() AND night=current_setting('sm.night',true)));
  -- El disparador BEFORE consume la orden. La comprobación posterior de RLS
  -- necesita ver la actualización de esa misma sentencia.
  CREATE FUNCTION catalogo_privado.night_claimed(id uuid,who uuid,pin bytea,turn_on boolean)
    RETURNS boolean LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  BEGIN
    RETURN EXISTS(SELECT FROM pilot_order x WHERE x.ref=id AND x.institution=who
      AND x.transaction_id=pg_current_xact_id() AND x.night=current_setting('sm.night',true)
      AND x.fingerprint=pin AND x.operation=CASE WHEN turn_on THEN 'enable' ELSE 'disable' END);
  END $fn$;
  REVOKE ALL ON FUNCTION night_claimed(uuid,uuid,bytea,boolean) FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY night_event ON pair_event FOR INSERT TO sm_catalog_owner WITH CHECK(
    night_channel() AND night_claimed(order_id,institution_id,approval_hash,active));
  CREATE POLICY night_institution ON institutions FOR UPDATE TO sm_catalog_owner USING(false)
    WITH CHECK(night_channel() AND EXISTS(SELECT FROM pair_event e WHERE e.transaction_id=pg_current_xact_id()
      AND e.institution_id=institutions.id AND e.active=institutions.is_active));
  CREATE POLICY night_profile ON institution_profiles FOR UPDATE TO sm_catalog_owner USING(false)
    WITH CHECK(night_channel() AND EXISTS(SELECT FROM pair_event e WHERE e.transaction_id=pg_current_xact_id()
      AND e.institution_id=institution_profiles.institution_id AND e.active=institution_profiles.is_active));

  definition:=pg_get_functiondef('catalogo_privado.ordered_pair()'::regprocedure);
  original:=$old$IF session_user<>'postgres' OR NEW.approval_hash$old$;
  IF position(original in definition)=0 THEN RAISE EXCEPTION 'Par incompatible'; END IF;
  EXECUTE replace(definition,original,$new$IF (session_user<>'postgres' AND night_channel() IS NOT TRUE)
       OR NEW.approval_hash$new$);

  CREATE FUNCTION catalogo_privado.night_pair(raw text,pin text) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE
    q jsonb:=raw::jsonb;
    turn_on boolean:=q->>'action'='enable';
    who uuid:=(q->>'institution')::uuid;
    prev uuid:=(q->>'previous')::uuid;
    stamp timestamptz:=clock_timestamp();
    until_at timestamptz:=to_timestamp((q->>'until')::bigint);
    target text:=order_target();
  BEGIN
    IF night_channel() IS NOT TRUE OR NOT EXISTS(SELECT FROM pilot_order x WHERE x.night=pin
        AND x.fingerprint=sha256(convert_to(raw,'UTF8')) AND x.ref=(q->>'id')::uuid
        AND x.principals->>'operator'=q->>'operator' AND encode(x.human,'hex')=q->>'approver'
        AND x.operation=q->>'action' AND x.consumed IS NULL)
    THEN RAISE insufficient_privilege; END IF;
    PERFORM set_config('sm.pair_order',raw,true);
    LOCK TABLE institutions,institution_profiles,pair_event IN SHARE ROW EXCLUSIVE MODE;
    IF (raw IS JSON OBJECT WITH UNIQUE KEYS AND jsonb_typeof(q)='object'
        AND q-ARRAY['id','action','target','operator','approver','institution','pair','origin','since','until','previous','site_type','extra_seed','extractor','auto_until']='{}'::jsonb
        AND NOT EXISTS(SELECT FROM jsonb_each(q) e WHERE jsonb_typeof(e.value)<>'string')
        AND q->>'site_type' IN ('ecommerce','spa_js_heavy','traditional_ssr')
        AND (NOT q?'extractor' OR (turn_on AND q->>'extractor' ~ '^[0-9a-f]{64}$'))
        AND (NOT q?'auto_until' OR (q?'extractor' AND q->>'auto_until' ~ '^[0-9]{10}$'
          AND to_timestamp((q->>'auto_until')::bigint) BETWEEN until_at AND stamp+interval '7 days'))
        AND q->>'action' IN ('enable','disable') AND turn_on=NOT (q ? 'previous')
        AND q->>'id'=((q->>'id')::uuid)::text AND q->>'institution'=who::text
        AND q->>'target'=target
        AND q->>'operator'<>q->>'approver'
        AND q->>'operator' ~ '^[a-f0-9]{64}$' AND q->>'approver' ~ '^[a-f0-9]{64}$'
        AND q->>'pair' ~ '^[a-f0-9]{64}$' AND q->>'origin' ~ '^https://[a-z0-9.-]+$'
        AND q->>'since' ~ '^[0-9]{10}$' AND q->>'until' ~ '^[0-9]{10}$'
        AND (q->>'until')::bigint-(q->>'since')::bigint BETWEEN 1 AND 300
        AND to_timestamp((q->>'since')::bigint)<=stamp AND stamp<until_at) IS NOT TRUE
    THEN RAISE EXCEPTION 'Orden no acreditada'; END IF;
    IF NOT EXISTS(SELECT FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
        ON p.institution_id=i.id WHERE i.id=who AND p.site_type=q->>'site_type' AND i.is_active<>turn_on AND p.is_active<>turn_on
          AND (i.website_url=q->>'origin' OR starts_with(i.website_url,(q->>'origin')||'/'))
          AND (NOT (q ? 'extra_seed') OR (turn_on AND p.site_type='traditional_ssr'
            AND q->>'origin'='https://posgrado.utec.edu.pe'
            AND q->>'extra_seed'='https://posgrado.utec.edu.pe/cursos/programa-en-python'
            AND NOT (p.seed_urls ? (q->>'extra_seed'))))
          AND (NOT turn_on OR CASE q->>'origin'
            WHEN 'https://posgrado.utec.edu.pe' THEN p.site_type='traditional_ssr' AND
              (q ? 'extra_seed' OR p.seed_urls ? 'https://posgrado.utec.edu.pe/cursos/programa-en-python')
            WHEN 'https://www.datapath.ai' THEN p.site_type='spa_js_heavy' AND
              p.seed_urls ? 'https://www.datapath.ai/rutas/bootcamp-data-engineer'
            WHEN 'https://www.educacionit.com' THEN p.site_type='spa_js_heavy' AND
              p.seed_urls ? 'https://www.educacionit.com/curso-de-python-con-ia'
            ELSE true END)
          AND (NOT turn_on OR p.max_courses_per_run>0)
          AND jsonb_array_length(p.seed_urls)>0 AND NOT EXISTS(SELECT FROM jsonb_array_elements_text(p.seed_urls) s(url)
               WHERE (s.url=q->>'origin' OR starts_with(s.url,(q->>'origin')||'/')) IS NOT TRUE)
          AND sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))=decode(q->>'pair','hex'))
       OR (turn_on AND EXISTS(SELECT FROM catalogo_privado.pair_event
          WHERE site_type=q->>'site_type' OR origin=q->>'origin'))
       OR (NOT turn_on AND NOT EXISTS(SELECT FROM catalogo_privado.pair_event WHERE order_id=prev AND active AND site_type=q->>'site_type'
             AND institution_id=who AND origin=q->>'origin' AND pair_hash=decode(q->>'pair','hex')))
    THEN RAISE EXCEPTION 'Par, origen o estado incompatible'; END IF;
    INSERT INTO pair_event(order_id,institution_id,active,origin,pair_hash,operator_hash,approver_hash,approval_hash,previous_id,site_type,extra_seed,extractor,auto_until)
      VALUES ((q->>'id')::uuid,who,turn_on,q->>'origin',decode(q->>'pair','hex'),decode(q->>'operator','hex'),
        decode(q->>'approver','hex'),sha256(convert_to(raw,'UTF8')),prev,q->>'site_type',q->>'extra_seed',
        decode(q->>'extractor','hex'),to_timestamp((q->>'auto_until')::bigint));
    UPDATE institutions SET is_active=turn_on WHERE id=who AND is_active<>turn_on;
    IF NOT FOUND THEN RAISE EXCEPTION 'Institución ausente'; END IF;
    UPDATE institution_profiles SET is_active=turn_on WHERE institution_id=who AND is_active<>turn_on;
    IF NOT FOUND THEN RAISE EXCEPTION 'Perfil ausente'; END IF;
    IF NOT turn_on THEN
      -- Libera solo el lote de este par, aunque la estación siga abierta para otro tipo.
      UPDATE flow_batch SET phase='failed' WHERE institution_id=who AND phase='running';
    END IF;
    IF clock_timestamp()>=until_at THEN RAISE EXCEPTION 'Par vencido'; END IF;
  END $fn$;
  REVOKE ALL ON FUNCTION night_pair(text,text) FROM PUBLIC,anon,authenticated,service_role;

  SET LOCAL ROLE NONE;
  GRANT CREATE ON SCHEMA public TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  CREATE FUNCTION public.sm_night(body text,signature text) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE q jsonb; pin text; raw text; result jsonb;
  BEGIN
    IF session_user<>'authenticator' OR current_setting('role')<>'anon'
      OR current_setting('transaction_isolation')<>'read committed' OR octet_length(body)>65536
      OR EXISTS(SELECT FROM pg_roles WHERE rolname IN (session_user,current_user,'anon')
        AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication))
      OR EXISTS(SELECT FROM pg_auth_members WHERE member=current_user::regrole)
      OR EXISTS(SELECT FROM pg_roles r WHERE r.rolname LIKE 'sm_cert_%' AND pg_has_role(session_user,r.oid,'MEMBER'))
      OR (SELECT trim(pg_get_viewdef(oid)) FROM pg_class WHERE relnamespace='public'::regnamespace
        AND relname='studiamatch_esquema_certificacion') IS DISTINCT FROM 'SELECT ''20261230053014''::text AS version;'
    THEN RAISE insufficient_privilege; END IF;
    q:=night_auth(body,signature);
    pin:=q#>>'{args,0}';
    IF q->>'op'='ready' THEN result:='true';
    ELSE
      IF (pin ~ '^[0-9a-f]{64}$' AND EXISTS(SELECT FROM pilot_night n WHERE n.digest=pin AND n.target=order_target())) IS NOT TRUE
      THEN RAISE insufficient_privilege; END IF;
      PERFORM set_config('sm.night',pin,true);
      IF q->>'op'='read' AND jsonb_array_length(q->'args')=1 THEN
        result:=night_read(pin);
      ELSIF q->>'op'='propose' AND jsonb_array_length(q->'args')=3 AND jsonb_typeof(q#>'{args,2}')='object' THEN
        raw:=q#>>'{args,1}';
        PERFORM set_config('sm.command',raw,true);
        PERFORM propose_order(raw,q#>'{args,2}');
        IF raw::jsonb->>'action' IN ('enable','disable') THEN PERFORM night_pair(raw,pin); END IF;
        result:=to_jsonb(encode(sha256(convert_to(raw,'UTF8')),'hex'));
      ELSE RAISE insufficient_privilege; END IF;
    END IF;
    IF result IS NULL OR clock_timestamp()>=to_timestamp((q->>'end')::bigint) THEN RAISE insufficient_privilege; END IF;
    RETURN jsonb_build_object('version',q->>'version','scope','night','nonce',q->>'nonce','value',result);
  END $fn$;
  REVOKE ALL ON FUNCTION public.sm_night(text,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION public.sm_night(text,text) TO anon;
  SET LOCAL ROLE NONE;
  REVOKE CREATE ON SCHEMA public FROM sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261230053014'::text AS version;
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
  IF actual IS DISTINCT FROM 'd668f61815c1cf3d080e6c1a5dacfce693ced4e721393ec43c3709f3fb225028' THEN RAISE EXCEPTION 'Inventario 014 %',actual; END IF;
END
$certificacion$;
