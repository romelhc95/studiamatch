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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items)='d668f61815c1cf3d080e6c1a5dacfce693ced4e721393ec43c3709f3fb225028' AND  (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
    encode(sha256(convert_to(CASE WHEN version IN ('20261228023127','20261228031406','20261228045454','20261228144341','20261229032727','20261229192152','20261229200357','20261229214053','20261230023941','20261230033611','20261230053014')
       AND right(statements[1],15)='$certifica'||'cion$' THEN statements[1]||E';\n' ELSE statements[1] END,'UTF8')),'hex')
    ORDER BY version) FROM supabase_migrations.schema_migrations)
 IS NOT DISTINCT FROM ARRAY['20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23','20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f','20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941','20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab','20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27','20261228045454:studiamatch_flujo_privado:1:9c18348e56c69ad3d2cb92f4067b0740dc56acadceae85eaae0eaa8b0ed7abd0', '20261228144341:studiamatch_operacion_certificacion:1:75f8fe62651e05f97b552257db12537230a9c4d33dbacd56ef7e9a65dc47bc00', '20261229032727:studiamatch_transporte_https:1:41ab48ce3fb40d8b115b74906468de8065117ba66570c5985c969753a5e16d97', '20261229192152:studiamatch_semilla_dmc:1:d4cf351a7dfd0c22b5a13e11dff3faeb428ec6fb04076be3f03a31f1ff661f28', '20261229200357:studiamatch_piloto_tipos:1:84d301df735faf0605be4a11f3f4c1212935f3322b929bdad2bd75b06d0312df', '20261229214053:studiamatch_calidad:1:b6a1c7258770b56415b700eec4e673457d6b2e5ce6b8c8b2f93a73eae9d24d6b', '20261230023941:studiamatch_horarios:1:21c717c8ad6404c359d995709ae17c135d8b29179a813db251fc4179c0b83c07', '20261230033611:studiamatch_ordenes:1:52b77ba5ee77a58502ab78694f44ffe86201b52f6a737fcb57dd51183b304855', '20261230053014:studiamatch_piloto_nocturno:1:fa4df6dfe58105d785572136b1242639ef83c9d0fa39541eaedc15c1d84e3e69']
 AND (SELECT version FROM public.studiamatch_version_certificacion)='20261229032727') IS NOT TRUE THEN RAISE EXCEPTION 'Se exige 014 exacta'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO before_roles FROM pg_auth_members m;
  -- El custodio de instalación no concede login ni acceso de aplicación.
  IF EXISTS(SELECT FROM catalogo_privado.pair_event) OR EXISTS(SELECT FROM catalogo_privado.flow_batch)
    OR (SELECT count(*) FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
         ON i.id=p.institution_id WHERE NOT i.is_active AND NOT p.is_active)<>28
  THEN RAISE EXCEPTION 'Se requiere el piloto sin iniciar'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pilot_order) THEN RAISE EXCEPTION 'Órdenes existentes'; END IF;
  IF EXISTS(SELECT FROM catalogo_privado.pilot_night) THEN RAISE EXCEPTION 'Plan ya preparado'; END IF;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;

  -- Una autorización editorial posterior por decisión, con retiro terminal.
  CREATE TABLE catalogo_privado.pilot_release (
    approval uuid REFERENCES decision(request_id), action text CHECK(action IN ('publish','withdraw')),
    plan text NOT NULL REFERENCES pilot_night(digest), evidence bytea NOT NULL CHECK(octet_length(evidence)=32),
    authority bytea NOT NULL CHECK(octet_length(authority)=32), receipt bytea NOT NULL UNIQUE CHECK(octet_length(receipt)=32),
    reason text NOT NULL CHECK(length(btrim(reason)) BETWEEN 8 AND 300 AND reason !~ '[[:cntrl:]@]'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), valid_until timestamptz,
    PRIMARY KEY(approval,action), CHECK((action='publish')=(valid_until IS NOT NULL)),
    CHECK(isfinite(valid_until) AND valid_until>recorded_at)
  );
  ALTER TABLE pilot_release ENABLE ROW LEVEL SECURITY;
  ALTER TABLE pilot_release FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON pilot_release FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY release_read ON pilot_release FOR SELECT TO sm_catalog_owner USING(true);
  CREATE POLICY release_write ON pilot_release FOR INSERT TO sm_catalog_owner WITH CHECK(session_user='postgres');

  -- La máquina 014 valida las dos firmas al consumir. Volvemos a vincular cada
  -- efecto con su orden y las tres bajas con sus altas, sin reactivar el origen.
  CREATE FUNCTION catalogo_privado.pilot_closed(pin text) RETURNS boolean LANGUAGE sql VOLATILE
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
    SELECT n.mode='now' AND n.revoked IS NULL AND n.request IS NOT NULL AND n.authorized=n.starts
      AND n.target=order_target() AND n.digest=encode(sha256(convert_to(jsonb_build_array('night-014',
        jsonb_build_object('target',n.target,'cases',n.cases,'human',encode(n.human,'hex')),n.principals,
        extract(epoch FROM n.planned))::text,'UTF8')),'hex')
      AND NOT EXISTS(SELECT FROM institutions WHERE is_active)
      AND NOT EXISTS(SELECT FROM institution_profiles WHERE is_active)
      AND (SELECT count(*) FROM pair_event)=6
      AND (SELECT count(DISTINCT p.site_type)=3 AND count(*)=3
        FROM jsonb_array_elements(n.cases) j
        JOIN institutions i ON i.id::text=j->>'institution'
        JOIN institution_profiles p ON p.institution_id=i.id
        JOIN pair_event a ON a.institution_id=i.id AND a.active AND a.site_type=p.site_type
        JOIN pair_event z ON z.previous_id=a.order_id AND NOT z.active AND z.institution_id=i.id
        JOIN pilot_order x ON x.ref=a.order_id AND x.operation='enable' AND x.institution=i.id
        JOIN pilot_order y ON y.ref=z.order_id AND y.operation='disable' AND y.institution=i.id
        WHERE x.night=pin AND y.night=pin AND a.approval_hash=x.fingerprint AND z.approval_hash=y.fingerprint
          AND a.transaction_id=x.transaction_id AND z.transaction_id=y.transaction_id
          AND a.approver_hash=n.human AND z.approver_hash=n.human
          AND a.origin=z.origin AND a.site_type=z.site_type AND a.pair_hash=z.pair_hash
          AND a.origin=substring(i.website_url FROM '^https://[^/]+') AND z.recorded_at>a.recorded_at
          AND (SELECT count(DISTINCT step.operation) FROM pilot_order step WHERE step.night=pin
                AND step.institution=i.id AND step.operation IN ('enable','FG1','origin','FG2','disable'))=5
          AND a.extractor=sha256(convert_to(j->>'recipe','UTF8'))
          AND a.pair_hash=sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')))
      AND NOT EXISTS(SELECT FROM pilot_order x LEFT JOIN LATERAL
         (SELECT value j FROM jsonb_array_elements(n.cases) WHERE value->>'institution'=x.institution::text) k ON true
        WHERE (x.night=pin AND x.target=n.target AND x.principals=n.principals AND x.human=n.human
          AND x.proofs->>'operator' ~ '^[0-9a-f]{64}$' AND x.proofs->>'verifier' ~ '^[0-9a-f]{64}$'
          AND x.pair_hash=j->>'pair' AND x.rule_hash=j->>'extractor' AND x.consumed>=n.starts
          AND x.consumed<least(x.expires,n.ends) AND x.proposed>=n.starts AND x.transaction_id IS NOT NULL
          AND (x.operation NOT IN ('origin','FG2','FG3') OR x.address=(j->>'recipe')::jsonb#>>'{1,url}')
          AND CASE WHEN x.operation IN ('enable','disable') THEN EXISTS(SELECT FROM pair_event WHERE order_id=x.ref)
            WHEN x.operation='origin' THEN EXISTS(SELECT FROM source_proposal s WHERE s.approval_id=x.ref
              AND s.approved_by=n.human AND s.institution_id=x.institution AND s.detail_url=x.address)
            ELSE EXISTS(SELECT FROM flow_batch b JOIN flow_receipt r USING(batch,station,institution_id)
              JOIN flow_attempt f ON f.batch=r.batch AND f.item=r.item AND f.attempt=r.attempt
              WHERE b.batch=x.ref AND b.institution_id=x.institution AND b.station=x.operation
                AND b.phase='done' AND r.outcome='recorded' AND r.recorded_at<x.expires AND f.status=200)
          END) IS NOT TRUE)
    FROM pilot_night n WHERE n.digest=pin
  $fn$;

  -- Representación interna de 007. Exige el lote FG3 posterior a la aprobación
  -- automática de esa captura. No usa el acuerdo de una fuente activa.
  CREATE FUNCTION catalogo_privado.pilot_candidate(id_in uuid,pin text) RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER
    SET search_path=pg_catalog,catalogo_privado,pg_temp SET timezone='UTC' AS $fn$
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
JOIN course_state s ON s.course_id=d.course_id AND s.capture_id=f.capture_id AND s.institution_id=f.institution_id
JOIN source_proposal p ON p.source_id=f.source_id AND p.detail_url=o.url AND p.institution_id=s.institution_id
JOIN institution_profiles ip ON ip.institution_id=p.institution_id
JOIN observation m ON m.course_id=d.course_id AND m.edition_id=d.edition_id AND m.purpose='monitor'
JOIN flow_receipt r ON r.batch=m.batch AND m.round_id=r.round_id AND m.item=r.item AND m.attempt=r.attempt
JOIN pilot_order g ON g.ref=m.batch AND g.operation='FG3' AND g.institution=s.institution_id AND g.night=pin
JOIN pilot_order h ON h.ref=f.batch AND h.operation='FG2' AND h.institution=s.institution_id AND h.night=pin
JOIN pilot_order l ON l.ref=p.batch AND l.operation='FG1' AND l.institution=s.institution_id AND l.night=pin
JOIN pilot_order a ON a.ref=p.approval_id AND a.operation='origin' AND a.institution=s.institution_id AND a.night=pin
JOIN pair_event z ON z.institution_id=s.institution_id AND NOT z.active AND z.recorded_at>r.recorded_at
WHERE d.request_id=id_in AND d.action='approve' AND d.actor=sha256(convert_to('fg2-quality-v1','UTF8'))
  AND d.revision_no=1 AND s.version=v.state_version AND s.active AND NOT s.archived
  AND s.quality='complete' AND s.missing='{}' AND quality_gaps(v.snapshot)='{}'
  AND e.zone='America/Lima' AND e.starts>=(clock_timestamp() AT TIME ZONE e.zone)::date
  AND h.address=o.url AND g.address=o.url AND p.origin=z.origin
  AND p.profile_hash=sha256(convert_to((to_jsonb(ip)||'{"is_active":true}'::jsonb)::text,'UTF8'))
  AND o.batch=h.ref AND o.purpose='initial' AND o.observed_at=f.captured_at AND o.observed_digest=f.raw_hash
  AND o.observed_date=e.starts AND o.status=200 AND o.matched AND NOT o.mass_failure AND NOT o.source_down
  AND f.captured_at<=v.recorded_at AND v.recorded_at<=d.decided_at AND d.decided_at<m.observed_at
  AND m.source_id=o.source_id AND m.url=o.url AND m.observed_date=e.starts AND m.revision_no=d.revision_no
  AND m.digest=d.digest AND m.observed_digest=d.digest AND m.status=200 AND m.matched
  AND NOT m.mass_failure AND NOT m.source_down AND m.incident_at IS NULL AND m.observed_at<=clock_timestamp()
  AND clock_timestamp()<least(m.valid_until,o.valid_until,d.valid_until,p.valid_until,f.evidence_until)
  AND NOT EXISTS(SELECT FROM observation w WHERE w.source_id=m.source_id AND w.url=m.url
                 AND w.purpose='monitor' AND w.round_id<>m.round_id)
  AND NOT EXISTS(SELECT FROM decision w WHERE w.edition_id=e.edition_id AND w.request_id<>id_in)
  AND NOT EXISTS(SELECT FROM revision w WHERE w.edition_id=e.edition_id AND w.revision_no<>d.revision_no)
  AND pilot_closed(pin)
 ) cut
  $fn$;
  REVOKE ALL ON FUNCTION pilot_closed(text),pilot_candidate(uuid,text) FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION pilot_candidate(uuid,text) TO postgres;

  CREATE FUNCTION catalogo_privado.verify_release() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado,pg_temp AS $fn$
  DECLARE candidate jsonb;
  BEGIN
    IF session_user<>'postgres' THEN RAISE insufficient_privilege; END IF;
    NEW.recorded_at:=clock_timestamp();
    IF NEW.action='publish' THEN
      candidate:=pilot_candidate(NEW.approval,NEW.plan);
      IF (NEW.evidence=sha256(convert_to(candidate::text,'UTF8')) AND NEW.valid_until<=
         to_timestamp(least((candidate#>>'{binding,initial,until}')::numeric,
           (candidate#>>'{binding,decision,until}')::numeric,(candidate#>>'{monitor,until}')::numeric)/1000000.0)
         AND NEW.valid_until>clock_timestamp()) IS NOT TRUE
      THEN RAISE EXCEPTION 'Falta cierre, aprobación vigente o vigilancia'; END IF;
    ELSIF NOT EXISTS(SELECT FROM pilot_release WHERE action='publish' AND approval=NEW.approval
        AND plan=NEW.plan AND evidence=NEW.evidence) THEN RAISE EXCEPTION 'Publicación ajena'; END IF;
    RETURN NEW;
  END $fn$;
  REVOKE ALL ON FUNCTION verify_release() FROM PUBLIC,anon,authenticated,service_role;
  CREATE TRIGGER check_release BEFORE INSERT ON pilot_release FOR EACH ROW EXECUTE FUNCTION verify_release();

  -- Selector de dominio separado. El hash de par tradicional mantiene la
  -- exclusión de 011/013. Solo la lectura autenticada de Site usa este corte.
  definition:=pg_get_functiondef('catalogo_privado.edition_cut(uuid,bytea)'::regprocedure);
  original:=' PERFORM pg_advisory_xact_lock_shared(28031406);';
  replacement:=original||$new$
 SELECT jsonb_build_object('pilot','015','origin',a.origin,'type',a.site_type,
   'generation',((SELECT count(*) FROM pilot_release)+1)::text,
   'rows',coalesce((SELECT jsonb_agg(q.data||jsonb_build_object('releaseUntil',floor(extract(epoch FROM y.valid_until)*1000)::bigint))
     FROM pilot_release y JOIN decision d ON d.request_id=y.approval
     JOIN course_state s ON s.course_id=d.course_id AND s.institution_id=inst
     CROSS JOIN LATERAL (SELECT pilot_candidate(y.approval,y.plan) data OFFSET 0) q
     WHERE y.action='publish' AND y.plan=n.digest AND y.valid_until>clock_timestamp()
       AND y.evidence=sha256(convert_to(q.data::text,'UTF8'))
       AND NOT EXISTS(SELECT FROM pilot_release r WHERE r.action='withdraw' AND r.approval=y.approval)),'[]'::jsonb))
 INTO snapshot FROM pilot_night n JOIN pair_event a ON a.institution_id=inst AND a.active
 WHERE pair=sha256(convert_to('closed-015/'||n.digest||'/'||encode(a.pair_hash,'hex'),'UTF8'));
 IF FOUND THEN RETURN snapshot; END IF;
$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Corte incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  -- El cierre conserva la incidencia de modalidad para el Admin. No se abre
  -- el editor de fuentes inactivas ni se habilita una nueva decisión.
  definition:=pg_get_functiondef('catalogo_privado.panel_command(text,text)'::regprocedure);
  original:='WHERE i.is_active AND r.issue IS NOT NULL)';
  replacement:=original||$new$ || CASE WHEN business='admin' THEN (
        SELECT coalesce(jsonb_agg(jsonb_build_object('institution',inst.name,'course',c.name,
            'reason','mode','source',ord.address)),'[]'::jsonb)
        FROM pilot_order ord JOIN intake cap ON cap.batch=ord.ref AND cap.url=ord.address
          JOIN course_state st ON st.capture_id=cap.capture_id AND st.institution_id=ord.institution
          JOIN courses c ON c.id=st.course_id JOIN institutions inst ON inst.id=st.institution_id
        WHERE ord.operation='FG2' AND pilot_closed(ord.night) AND NOT inst.is_active
          AND st.active AND NOT st.archived AND st.quality='pending' AND st.missing=ARRAY['mode']::text[]
          AND NOT EXISTS(SELECT FROM decision dec WHERE dec.course_id=st.course_id)
      ) ELSE '[]'::jsonb END$new$;
  IF array_length(string_to_array(definition,original),1)<>2 THEN RAISE EXCEPTION 'Panel incompatible'; END IF;
  EXECUTE replace(definition,original,replacement);

  -- Misma RPC 014, mismo testigo 008 y ACL. Solo avanza la marca del esquema.
  SET LOCAL ROLE NONE;
  GRANT CREATE ON SCHEMA public TO sm_catalog_owner;
  SET LOCAL ROLE sm_catalog_owner;
  definition:=pg_get_functiondef('public.sm_night(text,text)'::regprocedure);
  IF array_length(string_to_array(definition,'20261230053014'),1)<>2 THEN RAISE EXCEPTION 'RPC incompatible'; END IF;
  EXECUTE replace(definition,'20261230053014','20261230093015');
  SET LOCAL ROLE NONE;
  REVOKE CREATE ON SCHEMA public FROM sm_catalog_owner;
  SET LOCAL search_path=pg_catalog;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM before_roles
     OR (SELECT relacl FROM pg_class WHERE oid=marker) IS DISTINCT FROM original_acl
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;

  CREATE OR REPLACE VIEW public.studiamatch_esquema_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261230093015'::text AS version;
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
  IF actual IS DISTINCT FROM 'da2295551d3b61ba9df121d36922bc64e31352c72b8f09b3d3a8e4d84deef205' THEN RAISE EXCEPTION 'Inventario 015 %',actual; END IF;
END
$certificacion$;
