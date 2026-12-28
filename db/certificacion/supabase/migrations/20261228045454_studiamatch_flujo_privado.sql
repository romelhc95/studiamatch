DO $certificacion$
DECLARE
  obj text;
  original pg_auth_members[];
  actual text;
  inventory CONSTANT text := $inventory$
WITH ns AS (SELECT * FROM pg_namespace WHERE nspname IN ('catalogo_privado','admin_privado')),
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
SELECT encode(sha256(convert_to(jsonb_agg(x ORDER BY x::text COLLATE "C")::text,'UTF8')),'hex') FROM items
$inventory$;
  owner_id oid := 'sm_catalog_owner'::regrole;
  marker oid := 'public.studiamatch_version_certificacion'::regclass;
  original_acl aclitem[];
  rpc_id oid := 'public.admin_signed_rpc(text,jsonb,text)'::regprocedure;
  rpc_acl aclitem[] := (SELECT proacl FROM pg_proc WHERE oid=rpc_id);
  public_acl aclitem[] := (SELECT nspacl FROM pg_namespace WHERE nspname='public');
BEGIN
  SET LOCAL search_path = pg_catalog;
  SET LOCAL lock_timeout = '2s';
  IF current_setting('server_version_num')::int / 10000 <> 17
     OR current_user<>'postgres' OR session_user<>current_user OR current_setting('role')<>'none'
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole)
     OR pg_has_role(owner_id,'SET') OR pg_has_role(owner_id,'USAGE')
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                     AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id OR member=owner_id)<>1
     OR NOT EXISTS (SELECT FROM pg_class WHERE oid=marker AND relkind='v' AND relowner='postgres'::regrole
          AND reloptions @> ARRAY['security_invoker=true','security_barrier=true']
          AND pg_get_viewdef(oid,false)=' SELECT ''20261228031406''::text AS version;')
     OR NOT has_table_privilege('anon',marker,'SELECT')
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND rolbypassrls)
     OR pg_has_role('sm_admin_reader','SET,USAGE')

     OR to_regprocedure('public.admin_signed_rpc(text,jsonb,text)') IS NULL
     OR to_regprocedure('admin_privado.hmac_sha256(bytea,bytea)') IS NULL
     OR (SELECT count(*) FROM pg_class c
          WHERE c.relkind='r' AND c.relrowsecurity AND c.relforcerowsecurity AND
            ((c.relnamespace='catalogo_privado'::regnamespace AND c.relowner='sm_catalog_owner'::regrole
              AND c.relname IN ('courses','institutions','categories','institution_profiles')) OR
             (c.relnamespace='admin_privado'::regnamespace AND c.relowner='sm_admin_reader'::regrole
              AND c.relname IN ('memberships','signing_keys','used_nonces')))) <> 7
     OR (SELECT count(*) FROM pg_class c JOIN (VALUES
         ('categories','60596c16559977e31c26096b7f8a6105f0d8436e75b5be3ff90e8da3257f25f0'),
         ('institutions','e3fa417180ceded93731c572de3a0fb72d67d8b16d5edb991941c754b8c702b9'),
         ('courses_public_effective','e3791a350459452cf763f5d50f6a5698fe38166934df4fdcdc31c58eef3b7ec6')
        ) AS expected(view_name,pin) ON c.relname=expected.view_name
        WHERE c.relnamespace='public'::regnamespace AND c.relkind='v'
          AND c.relowner='sm_catalog_owner'::regrole
          AND c.reloptions @> ARRAY['security_invoker=true','security_barrier=true']
          AND encode(sha256(convert_to(pg_get_viewdef(c.oid,false),'UTF8')),'hex')=expected.pin) <> 3
  THEN RAISE EXCEPTION 'Esquema de certificación incompatible'; END IF;

  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
        CASE WHEN version='20261228031406' AND octet_length(statements[1])=7859 AND
          encode(sha256(convert_to(statements[1],'UTF8')),'hex')='c25aa6fe91055e00d8eb39f8e4654fd22cb7d3d0a2beceecc0ef8bb58c24cc98'
          THEN encode(sha256(convert_to(statements[1]||E';\n','UTF8')),'hex')
          WHEN version='20261228023127' AND octet_length(statements[1])=3838 AND
          encode(sha256(convert_to(statements[1],'UTF8')),'hex')='c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55'
          THEN encode(sha256(convert_to(statements[1]||E';\n','UTF8')),'hex')
          ELSE encode(sha256(convert_to(statements[1],'UTF8')),'hex') END ORDER BY version)
      FROM supabase_migrations.schema_migrations) IS DISTINCT FROM ARRAY[
        '20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23',
        '20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f',
        '20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941',
        '20261228023127:studiamatch_version_certificacion:1:1309982ef062418da0f29a61ee7be5d40b21652b9842fc034e665fe838d91eab',
        '20261228031406:studiamatch_perfiles_instituciones:1:4e190581a758506c0d9e1244b99843eba6aeb028c743a5c6a6087e36b6f60b27'
      ] THEN RAISE EXCEPTION 'Historial previo incompatible'; END IF;

  SELECT relacl INTO original_acl FROM pg_class WHERE oid=marker;
  SELECT array_agg(m ORDER BY oid) INTO original FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_admin_reader;
  LOCK TABLE admin_privado.memberships,admin_privado.signing_keys,admin_privado.used_nonces IN SHARE MODE;
  SET LOCAL ROLE sm_catalog_owner;
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.categories,catalogo_privado.courses,
    catalogo_privado.institution_profiles IN SHARE MODE;
  LOCK TABLE catalogo_privado.courses IN ACCESS EXCLUSIVE MODE;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner,sm_admin_reader FROM postgres GRANTED BY postgres;
  EXECUTE inventory INTO actual;
  IF actual IS DISTINCT FROM 'be5849e56f64d5116fc9dd9dd59a9ff0076201bc4d7d312d056494ebc992e04f'
  THEN RAISE EXCEPTION 'Inventario privado incompatible'; END IF;
  IF EXISTS(SELECT FROM admin_privado.memberships UNION ALL SELECT FROM admin_privado.signing_keys
    UNION ALL SELECT FROM admin_privado.used_nonces UNION ALL SELECT FROM catalogo_privado.institutions
    UNION ALL SELECT FROM catalogo_privado.categories UNION ALL SELECT FROM catalogo_privado.courses
    UNION ALL SELECT FROM catalogo_privado.institution_profiles)
  THEN RAISE EXCEPTION 'La instalación requiere las siete tablas vacías'; END IF;
  -- 001b proyecta NULL tipado. Rechazar incluso dependencias locales que RESTRICT retiraría.
  IF EXISTS (SELECT FROM pg_depend d JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
    WHERE d.refclassid='pg_class'::regclass AND a.attrelid='catalogo_privado.courses'::regclass
      AND a.attname IN ('view_count','comparison_count'))
  THEN RAISE EXCEPTION 'Contadores con dependencias'; END IF;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  ALTER TABLE catalogo_privado.courses DROP COLUMN view_count RESTRICT, DROP COLUMN comparison_count RESTRICT;
  SET LOCAL ROLE sm_admin_reader;
  CREATE TABLE admin_privado.access_audit (
    event_id uuid PRIMARY KEY, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    event text NOT NULL CHECK(event IN ('alta','suspension','retirada','baja_auth','rol_admin')),
    subject_hash bytea NOT NULL CHECK(octet_length(subject_hash)=32),
    operator_hash bytea CHECK(octet_length(operator_hash)=32),
    order_hash bytea UNIQUE CHECK(octet_length(order_hash)=32),
    approval_hash bytea UNIQUE CHECK(octet_length(approval_hash)=32),
    request_hash bytea UNIQUE CHECK(octet_length(request_hash)=32),
    effective_until timestamptz CHECK(isfinite(effective_until) AND effective_until>recorded_at),
    CHECK ((event='rol_admin')=(request_hash IS NOT NULL) AND (event='rol_admin')=(effective_until IS NOT NULL)),
    CHECK ((event IN ('alta','suspension','retirada'))=(order_hash IS NOT NULL)
      AND (order_hash IS NULL)=(operator_hash IS NULL) AND (order_hash IS NULL)=(approval_hash IS NULL))
  );
  ALTER TABLE admin_privado.access_audit ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.access_audit FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON admin_privado.access_audit FROM PUBLIC,anon,authenticated,service_role;
  CREATE POLICY audit_emit ON admin_privado.access_audit FOR INSERT TO sm_admin_reader
    WITH CHECK (event IN ('rol_admin','baja_auth'));

  -- Solo el disparador puede cotejar el padre bajo la autoridad existente de postgres.
  -- El lector no recibe acceso a auth. Ningún llamador obtiene esta comprobación como RPC.
  GRANT USAGE, CREATE ON SCHEMA admin_privado TO postgres;
  SET LOCAL ROLE NONE;
  CREATE FUNCTION admin_privado.verify_cascade() RETURNS trigger
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $verify$
  BEGIN
    IF TG_RELID<>'admin_privado.memberships'::regclass OR TG_OP<>'DELETE' OR pg_trigger_depth()<2
       OR NOT EXISTS (
         SELECT FROM pg_constraint c WHERE c.conrelid=TG_RELID AND c.contype='f'
           AND c.confrelid='auth.users'::regclass AND c.confdeltype='c' AND c.convalidated
           AND c.conkey=ARRAY[(SELECT attnum FROM pg_attribute WHERE attrelid=TG_RELID AND attname='user_id')]
           AND c.confkey=ARRAY[(SELECT attnum FROM pg_attribute WHERE attrelid=c.confrelid AND attname='id')])
       OR EXISTS (SELECT FROM auth.users WHERE id=OLD.user_id)
    THEN RAISE EXCEPTION 'Baja de Auth no acreditada'; END IF;
    RETURN OLD;
  END
  $verify$;
  REVOKE ALL ON FUNCTION admin_privado.verify_cascade() FROM PUBLIC,anon,authenticated,service_role;
  GRANT EXECUTE ON FUNCTION admin_privado.verify_cascade() TO sm_admin_reader;
  GRANT USAGE, CREATE ON SCHEMA public TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  CREATE TRIGGER verify_parent BEFORE DELETE ON admin_privado.memberships
    FOR EACH ROW WHEN (pg_trigger_depth()>0) EXECUTE FUNCTION admin_privado.verify_cascade();
  CREATE FUNCTION admin_privado.record_cascade() RETURNS trigger
  LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $record$
  BEGIN
    IF TG_RELID<>'admin_privado.memberships'::regclass OR TG_OP<>'DELETE' OR pg_trigger_depth()<2
    THEN RAISE EXCEPTION 'Origen de baja inválido'; END IF;
    INSERT INTO admin_privado.access_audit(event_id,event,subject_hash)
      VALUES (gen_random_uuid(),'baja_auth',sha256(convert_to(OLD.user_id::text,'UTF8')));
    IF NOT FOUND THEN RAISE EXCEPTION 'Baja sin acuse'; END IF;
    RETURN OLD;
  END
  $record$;
  REVOKE ALL ON FUNCTION admin_privado.record_cascade() FROM PUBLIC,anon,authenticated,service_role;
  CREATE TRIGGER z_record_parent BEFORE DELETE ON admin_privado.memberships
    FOR EACH ROW WHEN (pg_trigger_depth()>0) EXECUTE FUNCTION admin_privado.record_cascade();
  SET LOCAL ROLE NONE;
  REVOKE EXECUTE ON FUNCTION admin_privado.verify_cascade() FROM sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  REVOKE USAGE, CREATE ON SCHEMA admin_privado FROM postgres;

  -- Conserva identidad, firma, propietario y ACL de 002.
  CREATE OR REPLACE FUNCTION public.admin_signed_rpc(p_rpc_name text, p_args jsonb, p_signed_payload text)
  RETURNS text LANGUAGE plpgsql VOLATILE SECURITY DEFINER
  SET search_path=pg_catalog, pg_temp
  AS $rpc$
  DECLARE
    claims jsonb;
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
    IF EXISTS (SELECT FROM admin_privado.memberships m
               WHERE m.user_id=actor::uuid AND m.active AND m.account_status='ready' AND m.role='admin')
       AND EXISTS (SELECT FROM admin_privado.signing_keys k WHERE k.key_id=kid AND k.secret=key_text
                   AND k.project_ref=ref AND k.created_at=starts AND k.valid_until=ends
                   AND k.created_at<=clock_timestamp() AND k.valid_until>clock_timestamp())
       AND NOT EXISTS (SELECT FROM admin_privado.signing_keys x WHERE x.key_id<>kid
                       AND x.created_at<=clock_timestamp() AND x.valid_until>clock_timestamp())
       AND clock_timestamp()<deadline
    THEN
      INSERT INTO admin_privado.access_audit(event_id,event,subject_hash,request_hash,effective_until)
      VALUES (gen_random_uuid(),'rol_admin',sha256(convert_to(actor,'UTF8')),
        sha256(convert_to(concat_ws(E'\n','studiamatch-admin-rpc-payload-v1',ref,'POST',
          'admin_signed_rpc',p_rpc_name,canonical,p_signed_payload),'UTF8')),deadline);
      IF NOT FOUND OR clock_timestamp()>=deadline THEN RAISE EXCEPTION 'Acceso sin acuse vigente'; END IF;
      RETURN 'admin';
    END IF;
    RETURN NULL;
  END
  $rpc$;

  SET LOCAL ROLE NONE;
  REVOKE USAGE, CREATE ON SCHEMA public FROM sm_admin_reader;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=catalogo_privado,pg_catalog;

  -- Una propuesta anterior al directorio y su decisión inmutable. No crea el perfil.
  CREATE TABLE fg1_institution_candidate (
    request_id uuid PRIMARY KEY, institution_id uuid NOT NULL,
    version smallint NOT NULL CHECK(version IN (1,2)), prior smallint,
    origin text NOT NULL CHECK(origin ~ '^https://[a-z0-9.-]+$'),
    name text NOT NULL CHECK(btrim(name)<>''), slug text NOT NULL CHECK(slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    evidence bytea NOT NULL CHECK(octet_length(evidence)=32),
    action text NOT NULL, actor bytea NOT NULL CHECK(octet_length(actor)=32),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK((version=1 AND prior IS NULL AND action='propose') OR
          (version=2 AND prior IS NOT DISTINCT FROM 1 AND action IN ('accept','reject'))),
    UNIQUE(institution_id,version), UNIQUE(origin,version), UNIQUE(slug,version),
    UNIQUE(institution_id,version,origin,slug,name,evidence),
    FOREIGN KEY(institution_id,prior,origin,slug,name,evidence)
      REFERENCES fg1_institution_candidate(institution_id,version,origin,slug,name,evidence)
  );
  CREATE TABLE flow_control (
    station text PRIMARY KEY CHECK(station IN ('FG1','FG2','FG3')),
    paused boolean NOT NULL DEFAULT true, circuit_open boolean NOT NULL DEFAULT true,
    max_attempts int NOT NULL CHECK(max_attempts BETWEEN 1 AND 3),
    budget int NOT NULL CHECK(budget>0)
  );
  CREATE TABLE flow_batch (
    batch uuid PRIMARY KEY, station text NOT NULL REFERENCES flow_control,
    institution_id uuid NOT NULL REFERENCES institution_profiles,
    source_id uuid, CHECK((station='FG1')=(source_id IS NULL)),
    manifest bytea NOT NULL CHECK(octet_length(manifest)=32),
    operator_hash bytea NOT NULL CHECK(octet_length(operator_hash)=32),
    phase text NOT NULL DEFAULT 'paused' CHECK(phase IN ('running','paused','skipped','failed','done','archived')),
    started_at timestamptz NOT NULL, lease_until timestamptz,
    CHECK(isfinite(started_at) AND (phase<>'running' OR
      (lease_until IS NOT NULL AND isfinite(lease_until) AND lease_until>started_at))),
    UNIQUE(station,institution_id,manifest), UNIQUE(batch,station,institution_id)
  );
  CREATE UNIQUE INDEX flow_writer ON flow_batch(station,institution_id) WHERE phase='running';
  CREATE TABLE flow_attempt (
    batch uuid REFERENCES flow_batch, item uuid, attempt int CHECK(attempt BETWEEN 1 AND 3),
    observed_at timestamptz NOT NULL CHECK(isfinite(observed_at)),
    status int NOT NULL CHECK(status BETWEEN 100 AND 599 OR status=0),
    resume_at timestamptz CHECK(resume_at>observed_at), PRIMARY KEY(batch,item,attempt)
  );
  CREATE TABLE flow_receipt (
    batch uuid, item uuid, attempt int NOT NULL, station text NOT NULL, institution_id uuid NOT NULL,
    outcome text NOT NULL CHECK(outcome IN ('recorded','failed','skipped')),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), round_id uuid UNIQUE,
    CHECK((station='FG3' AND outcome='recorded')=(round_id IS NOT NULL)),
    PRIMARY KEY(batch,item), FOREIGN KEY(batch,item,attempt) REFERENCES flow_attempt,
    FOREIGN KEY(batch,station,institution_id) REFERENCES flow_batch(batch,station,institution_id)
  );
  CREATE TABLE source_proposal (
    source_id uuid PRIMARY KEY, institution_id uuid NOT NULL REFERENCES institution_profiles,
    batch uuid NOT NULL,item uuid NOT NULL, FOREIGN KEY(batch,item) REFERENCES flow_receipt,
    origin text NOT NULL CHECK(origin ~ '^https://[a-z0-9.-]+$'),
    profile_hash bytea NOT NULL CHECK(octet_length(profile_hash)=32),
    proposed_at timestamptz NOT NULL, approval_id uuid UNIQUE,
    approved_by bytea CHECK(octet_length(approved_by)=32), approved_at timestamptz, valid_until timestamptz,
    CHECK(num_nonnulls(approval_id,approved_by,approved_at,valid_until) IN (0,4)),
    CHECK(proposed_at<=approved_at AND isfinite(valid_until) AND valid_until>approved_at),
    UNIQUE(source_id,institution_id), UNIQUE(batch,item)
  );
  ALTER TABLE flow_batch ADD FOREIGN KEY(source_id,institution_id) REFERENCES source_proposal(source_id,institution_id);
  CREATE TABLE intake (
    capture_id uuid PRIMARY KEY, batch uuid NOT NULL, item uuid NOT NULL,
    FOREIGN KEY(batch,item) REFERENCES flow_receipt, UNIQUE(batch,item),
    source_id uuid NOT NULL, institution_id uuid NOT NULL,
    FOREIGN KEY(source_id,institution_id) REFERENCES source_proposal(source_id,institution_id),
    url text NOT NULL, captured_at timestamptz NOT NULL, raw_hash bytea NOT NULL CHECK(octet_length(raw_hash)=32),
    raw_ref uuid NOT NULL UNIQUE, attested_dates date[] NOT NULL CHECK(array_position(attested_dates,NULL) IS NULL),
    evidence_until timestamptz NOT NULL CHECK(isfinite(evidence_until) AND evidence_until>captured_at),
    UNIQUE(capture_id,institution_id,url)
  );
  CREATE TABLE stage_result (
    capture_id uuid REFERENCES intake, stage text CHECK(stage IN ('normalized','enriched','classified')),
    version int CHECK(version>0), attempt int CHECK(attempt>0), done boolean NOT NULL,
    output_ref uuid UNIQUE, output_hash bytea CHECK(octet_length(output_hash)=32),
    diagnostic text CHECK(diagnostic IN ('incomplete','timeout','invalid','unclassified')),
    finished_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    category_id uuid REFERENCES categories, verified boolean NOT NULL DEFAULT false,
    field_sources jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(field_sources)='object'),
    PRIMARY KEY(capture_id,stage,version,attempt),
    CHECK(done=(output_ref IS NOT NULL) AND done=(output_hash IS NOT NULL)),
    CHECK((done AND (diagnostic IS NULL OR diagnostic='unclassified')) OR (NOT done AND diagnostic IS NOT NULL)),
    CHECK((done AND stage='classified') OR (category_id IS NULL AND NOT verified AND field_sources='{}'::jsonb)),
    CHECK(diagnostic IS DISTINCT FROM 'unclassified' OR (stage='classified' AND category_id IS NULL))
  );
  CREATE UNIQUE INDEX stage_once ON stage_result(capture_id,stage,version) WHERE done;
  CREATE TABLE course_state (
    course_id uuid PRIMARY KEY REFERENCES courses, institution_id uuid NOT NULL, url text NOT NULL,
    capture_id uuid NOT NULL, FOREIGN KEY(capture_id,institution_id,url) REFERENCES intake(capture_id,institution_id,url),
    stage_version int NOT NULL CHECK(stage_version>0), UNIQUE(institution_id,url), version bigint NOT NULL CHECK(version>0),
    active boolean NOT NULL DEFAULT false, quality text NOT NULL DEFAULT 'pending' CHECK(quality IN ('pending','complete','blocked')),
    missing text[] NOT NULL, manual jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(manual)='object'
      AND manual - ARRAY['name','price_pen','price_status','mode','duration','description_long','syllabus',
      'target_audience','requirements','certification','benefits','objectives','start_date_text']='{}'::jsonb),
    CHECK(quality<>'complete' OR cardinality(missing)=0),
    actor bytea NOT NULL CHECK(octet_length(actor)=32), request_id uuid NOT NULL UNIQUE,
    reason text NOT NULL CHECK(btrim(reason)<>'')
  );
  CREATE TABLE edition (
    edition_id bigint PRIMARY KEY CHECK(edition_id>0), course_id uuid NOT NULL REFERENCES course_state,
    starts date NOT NULL CHECK(isfinite(starts)), zone text NOT NULL, authority text NOT NULL CHECK(btrim(authority)<>''),
    UNIQUE(course_id,starts), UNIQUE(course_id,edition_id)
  );
  CREATE TABLE revision (
    course_id uuid NOT NULL, edition_id bigint, revision_no bigint CHECK(revision_no>0), PRIMARY KEY(edition_id,revision_no),
    FOREIGN KEY(course_id,edition_id) REFERENCES edition(course_id,edition_id),
    capture_id uuid NOT NULL REFERENCES intake, state_version bigint NOT NULL, stage_version int NOT NULL,
    recorded_at timestamptz NOT NULL, snapshot jsonb NOT NULL, digest bytea NOT NULL CHECK(octet_length(digest)=32),
    actor bytea NOT NULL CHECK(octet_length(actor)=32), request_id uuid NOT NULL UNIQUE, reason text NOT NULL CHECK(btrim(reason)<>''),
    UNIQUE(course_id,edition_id,revision_no,digest)
  );
  CREATE TABLE observation (
    round_id uuid PRIMARY KEY, batch uuid NOT NULL, item uuid NOT NULL, attempt int NOT NULL,
    purpose text NOT NULL CHECK(purpose IN ('initial','monitor')), actor bytea NOT NULL CHECK(octet_length(actor)=32),
    source_id uuid NOT NULL REFERENCES source_proposal, FOREIGN KEY(batch,item) REFERENCES flow_receipt,
    UNIQUE(batch,item,edition_id,revision_no),
    course_id uuid NOT NULL, edition_id bigint NOT NULL, revision_no bigint NOT NULL, digest bytea NOT NULL,
    FOREIGN KEY(course_id,edition_id,revision_no,digest) REFERENCES revision(course_id,edition_id,revision_no,digest),
    url text NOT NULL, observed_at timestamptz NOT NULL, valid_until timestamptz NOT NULL,
    CHECK(isfinite(valid_until) AND valid_until>observed_at),
    status int NOT NULL CHECK(status BETWEEN 100 AND 599 OR status=0),
    matched boolean NOT NULL, observed_date date, observed_digest bytea CHECK(octet_length(observed_digest)=32),
    mass_failure boolean NOT NULL DEFAULT false, incident_at timestamptz, source_down boolean NOT NULL DEFAULT false,
    agreement bytea, UNIQUE(round_id,course_id,edition_id,revision_no,digest)
  );
  CREATE UNIQUE INDEX monitor_round ON observation(source_id,url,observed_at) WHERE purpose='monitor';
  ALTER TABLE flow_receipt ADD FOREIGN KEY(round_id) REFERENCES observation(round_id) DEFERRABLE INITIALLY DEFERRED;
  CREATE TABLE decision (
    request_id uuid PRIMARY KEY, course_id uuid NOT NULL, edition_id bigint NOT NULL,
    revision_no bigint NOT NULL,digest bytea NOT NULL,round_id uuid NOT NULL,
    FOREIGN KEY(round_id,course_id,edition_id,revision_no,digest) REFERENCES observation(round_id,course_id,edition_id,revision_no,digest),
    action text NOT NULL CHECK(action IN ('approve','withdraw')), previous_id uuid REFERENCES decision,
    actor bytea NOT NULL CHECK(octet_length(actor)=32), reason text NOT NULL CHECK(btrim(reason)<>''),
    decided_at timestamptz NOT NULL, valid_until timestamptz,
    CHECK((action='approve')=(valid_until IS NOT NULL)), CHECK(isfinite(valid_until) AND valid_until>decided_at),
    CHECK((action='withdraw')=(previous_id IS NOT NULL)), UNIQUE(edition_id,revision_no,action)
  );
  CREATE UNIQUE INDEX terminal ON decision(edition_id) WHERE action='withdraw';
  CREATE TABLE editorial_log (
    request_id uuid PRIMARY KEY, course_id uuid NOT NULL REFERENCES courses, edition_id bigint,
    FOREIGN KEY(course_id,edition_id) REFERENCES edition(course_id,edition_id),
    actor bytea NOT NULL CHECK(octet_length(actor)=32), action text NOT NULL CHECK(action IN ('state','draft','approve','withdraw','source_down')),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),reason text NOT NULL,
    before_data jsonb, after_data jsonb NOT NULL
  );

  -- La ausencia de control equivale a pausa. Conservar un lote terminado no habilita otra ejecución.
  CREATE FUNCTION source_valid(src uuid, inst uuid, address text, stamp timestamptz) RETURNS boolean
    LANGUAGE sql STABLE SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
    SELECT EXISTS(SELECT FROM source_proposal p JOIN institution_profiles ip USING(institution_id)
      JOIN flow_batch b ON b.batch=p.batch AND b.phase IN ('running','done')
      WHERE p.source_id=src AND p.institution_id=inst AND starts_with(address,p.origin||'/')
        AND ip.is_active AND EXISTS(SELECT FROM institutions i WHERE i.id=inst AND i.is_active
          AND (i.website_url=p.origin OR starts_with(i.website_url,p.origin||'/')))
        AND p.approved_at<=stamp AND stamp<p.valid_until
        AND p.profile_hash=sha256(convert_to(to_jsonb(ip)::text,'UTF8')))
  $fn$;

  -- Serializar el intento con la pausa, el cierre del lote y la identidad de la fuente.
  CREATE FUNCTION check_running(b flow_batch) RETURNS void LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE t timestamptz; p source_proposal;
  BEGIN
    IF b.phase<>'running' THEN RAISE EXCEPTION 'Lote cerrado'; END IF;
    PERFORM FROM flow_control k JOIN institutions i ON i.id=b.institution_id
      JOIN institution_profiles ip ON ip.institution_id=i.id WHERE k.station=b.station AND
      NOT k.paused AND NOT k.circuit_open AND i.is_active AND ip.is_active FOR SHARE OF k,i,ip;
    IF NOT FOUND THEN RAISE EXCEPTION 'Estación inactiva'; END IF;
    IF b.station<>'FG1' THEN
      SELECT x.* INTO STRICT p FROM source_proposal x JOIN flow_batch y ON y.batch=x.batch
        WHERE x.source_id=b.source_id AND y.phase IN ('running','done') FOR SHARE OF x,y;
    END IF;
    t:=clock_timestamp();
    IF b.started_at>t OR b.lease_until IS NULL OR b.lease_until<=t THEN RAISE EXCEPTION 'Lote fuera de plazo'; END IF;
    IF b.station<>'FG1' AND NOT source_valid(p.source_id,b.institution_id,p.origin||'/',t)
    THEN RAISE EXCEPTION 'Origen sin autorización'; END IF;
  END $fn$;

  CREATE FUNCTION guard_run() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE b flow_batch; a flow_attempt; k flow_control; parent text;
  BEGIN
    IF TG_TABLE_NAME='flow_batch' THEN
      IF TG_OP='UPDATE' AND (OLD.phase='archived' OR
        (OLD.phase IN ('done','failed','skipped') AND NEW.phase<>'archived') OR
        to_jsonb(NEW)-ARRAY['phase','lease_until']<>to_jsonb(OLD)-ARRAY['phase','lease_until'])
      THEN RAISE EXCEPTION 'Lote cerrado o discordante'; END IF;
      IF TG_OP='INSERT' AND NEW.phase NOT IN ('paused','running','skipped')
        OR TG_OP='UPDATE' AND NEW.phase='done' AND OLD.phase<>'running'
      THEN RAISE EXCEPTION 'Transición de lote inválida'; END IF;
      IF NEW.phase='running' AND NEW.station<>'FG1' AND NOT EXISTS(SELECT FROM source_proposal p WHERE p.source_id=NEW.source_id
        AND source_valid(p.source_id,NEW.institution_id,p.origin||'/',NEW.started_at))
      THEN RAISE EXCEPTION 'Origen sin autorización'; END IF;
      IF NEW.phase='running' THEN PERFORM check_running(NEW); END IF;
      RETURN NEW;
    END IF;
    IF TG_TABLE_NAME='stage_result' THEN
      SELECT x.* INTO STRICT b FROM intake f JOIN flow_batch x ON x.batch=f.batch
        WHERE f.capture_id=NEW.capture_id FOR UPDATE OF x,f;
      PERFORM check_running(b);
      IF NEW.finished_at>clock_timestamp() THEN RAISE EXCEPTION 'Etapa futura'; END IF;
      parent:=CASE NEW.stage WHEN 'enriched' THEN 'normalized' WHEN 'classified' THEN 'enriched' END;
      IF (parent IS NOT NULL AND NOT EXISTS(SELECT FROM stage_result WHERE capture_id=NEW.capture_id
          AND stage=parent AND version=NEW.version AND done AND finished_at<=NEW.finished_at))
        OR EXISTS(SELECT FROM stage_result WHERE capture_id=NEW.capture_id AND version=NEW.version AND stage=NEW.stage AND done)
        OR NEW.attempt<>(SELECT count(*)+1 FROM stage_result WHERE capture_id=NEW.capture_id AND version=NEW.version AND stage=NEW.stage)
        OR NOT EXISTS(SELECT FROM intake f JOIN flow_control ctl ON ctl.station='FG2'
            WHERE f.capture_id=NEW.capture_id AND NEW.attempt<=ctl.max_attempts AND f.captured_at<=NEW.finished_at)
      THEN RAISE EXCEPTION 'Etapa incoherente'; END IF;
      RETURN NEW;
    END IF;
    SELECT * INTO STRICT b FROM flow_batch WHERE batch=NEW.batch FOR UPDATE;
    IF TG_TABLE_NAME='source_proposal' AND TG_OP='UPDATE' THEN
      IF b.phase NOT IN ('running','done') OR OLD.approval_id IS NOT NULL OR NEW.approval_id IS NULL
        OR NEW.approved_by=b.operator_hash OR NEW.approved_at>clock_timestamp() OR NEW.valid_until<=clock_timestamp()
        OR to_jsonb(NEW)-ARRAY['approval_id','approved_by','approved_at','valid_until']<>to_jsonb(OLD)-ARRAY['approval_id','approved_by','approved_at','valid_until']
      THEN RAISE EXCEPTION 'Aprobación de origen incompatible'; END IF;
    ELSE
      PERFORM check_running(b);
    END IF;
    SELECT * INTO STRICT k FROM flow_control WHERE station=b.station;
    SELECT * INTO a FROM flow_attempt WHERE batch=b.batch AND item=NEW.item ORDER BY attempt DESC LIMIT 1;
    IF TG_TABLE_NAME='flow_attempt' THEN
      IF NEW.attempt<>coalesce(a.attempt,0)+1 OR NEW.attempt>k.max_attempts OR NEW.observed_at<b.started_at
         OR NEW.observed_at>clock_timestamp() OR (b.station<>'FG1' AND NOT EXISTS(
           SELECT FROM source_proposal p WHERE p.source_id=b.source_id AND p.approved_at<=NEW.observed_at
           AND NEW.observed_at<p.valid_until)) OR (a.attempt IS NOT NULL AND
            (a.resume_at IS NULL OR NEW.observed_at<a.resume_at))
         OR EXISTS(SELECT FROM flow_receipt WHERE batch=b.batch AND item=NEW.item)
         OR (SELECT count(*) FROM flow_attempt WHERE batch=b.batch)>=k.budget
      THEN RAISE EXCEPTION 'Intento no admisible'; END IF;
    ELSIF TG_TABLE_NAME='flow_receipt' THEN
      IF NEW.attempt IS DISTINCT FROM a.attempt OR NEW.recorded_at<a.observed_at OR NEW.recorded_at>clock_timestamp()
      THEN RAISE EXCEPTION 'Acuse incompatible'; END IF;
    ELSE
      IF NOT EXISTS(SELECT FROM flow_receipt WHERE batch=b.batch AND item=NEW.item AND outcome='recorded'
          AND attempt=a.attempt) OR b.institution_id<>NEW.institution_id OR a.status<>200
      THEN RAISE EXCEPTION 'Falta recibo'; END IF;
      IF TG_TABLE_NAME='source_proposal' THEN
        IF b.station<>'FG1' OR NEW.proposed_at>clock_timestamp() OR NEW.proposed_at<a.observed_at
          OR (TG_OP='INSERT' AND NEW.approval_id IS NOT NULL) OR NOT EXISTS(SELECT FROM institution_profiles ip
          WHERE ip.institution_id=b.institution_id AND ip.is_active AND EXISTS(SELECT FROM institutions i WHERE i.id=b.institution_id AND i.is_active AND
            (i.website_url=NEW.origin OR starts_with(i.website_url,NEW.origin||'/')))
            AND NEW.profile_hash=sha256(convert_to(to_jsonb(ip)::text,'UTF8')))
          OR EXISTS(SELECT FROM fg1_institution_candidate g WHERE g.institution_id=b.institution_id
           AND g.version=1 AND NOT EXISTS(SELECT FROM fg1_institution_candidate y JOIN institutions i ON i.id=y.institution_id
             WHERE y.institution_id=g.institution_id AND y.action='accept' AND y.origin=NEW.origin AND y.actor<>g.actor
              AND (i.name,i.slug,i.website_url)=(y.name,y.slug,y.origin) AND y.recorded_at<=b.started_at))
        THEN RAISE EXCEPTION 'Perfil discordante'; END IF;
      ELSIF b.station<>'FG2' OR b.source_id IS DISTINCT FROM NEW.source_id OR NEW.captured_at<>a.observed_at
         OR NOT source_valid(b.source_id,b.institution_id,NEW.url,NEW.captured_at)
      THEN RAISE EXCEPTION 'Captura discordante'; END IF;
    END IF;
    RETURN NEW;
  END $fn$;
  FOREACH obj IN ARRAY ARRAY['flow_batch','flow_attempt','flow_receipt','source_proposal','intake','stage_result'] LOOP
    EXECUTE format('CREATE TRIGGER validate_run BEFORE INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION guard_run()',obj);
  END LOOP;

  -- El borrador se forma con la captura, el estado manual y las relaciones vigentes.
  CREATE FUNCTION guard_editorial() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE s course_state; e edition; prior decision; t timestamptz:=statement_timestamp();
  BEGIN
    IF TG_TABLE_NAME='course_state' THEN
      IF NOT EXISTS(SELECT FROM courses c JOIN stage_result a ON a.capture_id=NEW.capture_id AND a.stage='classified'
          AND a.done AND a.version=NEW.stage_version AND c.category_id IS NOT DISTINCT FROM a.category_id
          WHERE c.id=NEW.course_id AND c.institution_id=NEW.institution_id AND c.url=NEW.url
            AND (NEW.quality<>'complete' OR (a.verified AND a.category_id IS NOT NULL AND a.field_sources<>'{}')))
         OR (TG_OP='INSERT' AND NEW.version<>1)
         OR (TG_OP='UPDATE' AND (NEW.course_id<>OLD.course_id OR NEW.version<>OLD.version+1
           OR NEW.institution_id<>OLD.institution_id OR NEW.url<>OLD.url
           OR ((NEW.capture_id,NEW.stage_version)<>(OLD.capture_id,OLD.stage_version) AND NEW.manual<>OLD.manual)))
      THEN RAISE EXCEPTION 'Estado de curso incompatible'; END IF;
      -- La admisión exige clasificación acreditada. Una baja previa nunca es un alta inicial.
      IF NEW.active AND (TG_OP='INSERT' OR NOT OLD.active OR NEW.capture_id<>OLD.capture_id OR NEW.stage_version<>OLD.stage_version)
        AND (NEW.quality<>'complete' OR EXISTS(SELECT FROM observation o WHERE o.source_down AND
             (o.course_id=NEW.course_id OR (o.url=NEW.url AND o.source_id=(SELECT source_id FROM intake WHERE capture_id=NEW.capture_id))))
          OR NOT EXISTS(SELECT FROM intake f JOIN flow_batch b USING(batch)
            WHERE f.capture_id=NEW.capture_id AND b.phase IN ('running','done')
              AND f.evidence_until>clock_timestamp() AND source_valid(f.source_id,f.institution_id,f.url,clock_timestamp())))
      THEN RAISE EXCEPTION 'Estado de curso incompatible'; END IF;
      IF TG_OP='UPDATE' AND OLD.active AND NOT NEW.active AND NOT EXISTS(
        SELECT FROM observation o WHERE o.round_id=NEW.request_id AND o.purpose='monitor' AND o.source_down
          AND o.actor=NEW.actor AND o.course_id=NEW.course_id AND o.url=NEW.url)
      THEN RAISE EXCEPTION 'Falta ronda terminal'; END IF;
      RETURN NEW;
    END IF;
    SELECT * INTO STRICT s FROM course_state WHERE course_id=NEW.course_id FOR UPDATE;
    SELECT * INTO STRICT e FROM edition WHERE edition_id=NEW.edition_id AND course_id=NEW.course_id;
    IF EXISTS(SELECT FROM decision WHERE edition_id=e.edition_id AND action='withdraw')
    THEN RAISE EXCEPTION 'Edición retirada'; END IF;
    IF TG_TABLE_NAME='revision' THEN
      IF NEW.revision_no<>(SELECT count(*)+1 FROM revision WHERE edition_id=e.edition_id)
        OR NOT EXISTS(SELECT FROM pg_timezone_names WHERE name=e.zone)
      THEN RAISE EXCEPTION 'Revisión o zona incompatible'; END IF;
      NEW.capture_id:=s.capture_id;
      NEW.state_version:=s.version;
      NEW.stage_version:=s.stage_version;
      NEW.recorded_at:=coalesce(NEW.recorded_at,t);
      IF NEW.recorded_at>t OR NEW.recorded_at<(SELECT captured_at FROM intake WHERE capture_id=s.capture_id)
      THEN RAISE EXCEPTION 'Revisión fuera de plazo'; END IF;
      SELECT (to_jsonb(c)-'roi_months') || s.manual || jsonb_build_object('start_date',e.starts,
          'institution_name',i.name,'institution_slug',i.slug,'category_name',k.name)
        INTO STRICT NEW.snapshot FROM courses c JOIN institutions i ON i.id=c.institution_id
        LEFT JOIN categories k ON k.id=c.category_id WHERE c.id=s.course_id AND c.url=s.url;
      NEW.digest:=sha256(convert_to(jsonb_build_array(e.edition_id,e.zone,s.version,s.capture_id,
        s.stage_version,NEW.revision_no,NEW.snapshot)::text,'UTF8'));
    ELSE
      NEW.decided_at:=coalesce(NEW.decided_at,t);
      IF NEW.decided_at>t THEN RAISE EXCEPTION 'Decisión futura'; END IF;
      IF NEW.action='withdraw' THEN
        SELECT * INTO STRICT prior FROM decision WHERE edition_id=e.edition_id ORDER BY revision_no DESC LIMIT 1;
        IF prior.decided_at>NEW.decided_at OR (prior.request_id,prior.revision_no,prior.digest,prior.round_id)
           IS DISTINCT FROM (NEW.previous_id,NEW.revision_no,NEW.digest,NEW.round_id)
        THEN RAISE EXCEPTION 'Retiro discordante'; END IF;
      ELSIF NOT EXISTS(SELECT FROM observation o JOIN revision v USING(course_id,edition_id,revision_no,digest)
        JOIN source_proposal p USING(source_id) JOIN courses c ON c.id=v.course_id
        JOIN institutions i ON i.id=c.institution_id JOIN categories k ON k.id=c.category_id
        WHERE (o.round_id,o.edition_id,o.revision_no,o.digest)=(NEW.round_id,e.edition_id,NEW.revision_no,NEW.digest)
         AND s.active AND s.quality='complete' AND s.capture_id=v.capture_id AND s.version=v.state_version
         AND v.snapshot=(to_jsonb(c)-'roi_months') || s.manual || jsonb_build_object('start_date',e.starts,
           'institution_name',i.name,'institution_slug',i.slug,'category_name',k.name)
         AND o.purpose='initial' AND EXISTS(SELECT FROM flow_batch b WHERE b.batch=o.batch AND b.phase IN ('running','done'))
         AND source_valid(p.source_id,s.institution_id,s.url,t)
         AND e.starts>=(t AT TIME ZONE e.zone)::date AND v.recorded_at<=NEW.decided_at AND o.observed_at<=NEW.decided_at AND t<o.valid_until AND t<NEW.valid_until
         AND NEW.valid_until<=least(o.valid_until,p.valid_until,(e.starts+1)::timestamp AT TIME ZONE e.zone)
         AND NOT EXISTS(SELECT FROM revision x WHERE x.edition_id=e.edition_id AND x.revision_no>v.revision_no)
         AND NOT EXISTS(SELECT FROM observation x WHERE x.source_id=p.source_id AND x.url=o.url
              AND x.purpose='monitor' AND x.observed_at>=o.observed_at))
      THEN RAISE EXCEPTION 'Falta revisión vigente'; END IF;
    END IF;
    RETURN NEW;
  END $fn$;
  CREATE TRIGGER state_guard BEFORE INSERT OR UPDATE ON course_state FOR EACH ROW EXECUTE FUNCTION guard_editorial();
  CREATE TRIGGER revision_guard BEFORE INSERT ON revision FOR EACH ROW EXECUTE FUNCTION guard_editorial();
  CREATE TRIGGER decision_guard BEFORE INSERT ON decision FOR EACH ROW EXECUTE FUNCTION guard_editorial();

  CREATE FUNCTION journal() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE event text; row_data jsonb:=to_jsonb(NEW);
  BEGIN
    event:=CASE TG_TABLE_NAME WHEN 'revision' THEN 'draft' WHEN 'decision' THEN row_data->>'action'
      WHEN 'course_state' THEN CASE WHEN TG_OP='UPDATE' AND (to_jsonb(OLD)->>'active')::boolean AND NOT (row_data->>'active')::boolean
        THEN 'source_down' ELSE 'state' END END;
    INSERT INTO editorial_log(request_id,course_id,edition_id,actor,action,reason,before_data,after_data)
    VALUES(NEW.request_id,NEW.course_id,(row_data->>'edition_id')::bigint,NEW.actor,event,NEW.reason,to_jsonb(OLD),row_data);
    RETURN NULL;
  END $fn$;
  FOREACH obj IN ARRAY ARRAY['course_state','revision','decision'] LOOP
    EXECUTE format('CREATE TRIGGER journal AFTER INSERT OR UPDATE ON %I FOR EACH ROW EXECUTE FUNCTION journal()',obj);
  END LOOP;

  -- La aprobación vigente no depende de la visibilidad de la ficha ni de un borrador posterior.
  CREATE FUNCTION agreed(eid bigint) RETURNS uuid LANGUAGE sql VOLATILE
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
    SELECT d.request_id FROM decision d JOIN edition e USING(course_id,edition_id)
    JOIN course_state s USING(course_id) JOIN observation o USING(course_id,edition_id,revision_no,digest,round_id)
    JOIN revision v USING(course_id,edition_id,revision_no,digest)
    JOIN editorial_log l ON l.request_id=d.request_id AND l.action='approve' AND l.after_data=to_jsonb(d)
    JOIN courses c ON c.id=s.course_id AND c.url=s.url AND c.institution_id=s.institution_id
    JOIN institutions i ON i.id=c.institution_id JOIN categories k ON k.id=c.category_id
    CROSS JOIN (SELECT clock_timestamp() AS checked_at) stamp
    WHERE d.edition_id=eid AND d.action='approve' AND s.active AND s.quality<>'blocked'
      AND EXISTS(SELECT FROM flow_batch b WHERE b.batch=o.batch AND b.phase IN ('running','done'))
      AND s.capture_id=v.capture_id AND s.stage_version=v.stage_version AND o.url=s.url
      AND v.snapshot @> jsonb_build_object('institution_id',i.id,'institution_name',i.name,'institution_slug',i.slug,
           'category_id',k.id,'category_name',k.name,'slug',c.slug)
      AND source_valid(o.source_id,s.institution_id,o.url,stamp.checked_at)
      AND e.starts>=(stamp.checked_at AT TIME ZONE e.zone)::date
      AND stamp.checked_at<least(o.valid_until,d.valid_until)
      AND NOT EXISTS(SELECT FROM decision x WHERE x.edition_id=eid
          AND (x.action='withdraw' OR x.revision_no>d.revision_no))
  $fn$;

  -- Criterio privado de evidencia. No sustituye las vistas públicas ni habilita un perfil.
  CREATE FUNCTION evidence_current(eid bigint) RETURNS boolean LANGUAGE sql VOLATILE
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
    SELECT EXISTS(SELECT FROM decision d JOIN observation o USING(round_id)
      WHERE d.request_id=agreed(eid)
        AND clock_timestamp()<least(d.valid_until,o.valid_until,(
          SELECT m.valid_until FROM observation m WHERE m.source_id=o.source_id AND m.url=o.url
            AND m.purpose='monitor' AND m.observed_at>=o.observed_at ORDER BY m.observed_at DESC LIMIT 1))
        AND NOT EXISTS(
        SELECT FROM observation x WHERE x.source_id=o.source_id AND x.url=o.url
         AND x.purpose='monitor' AND x.observed_at>=o.observed_at
         AND (x.status<>200 OR NOT x.matched OR x.mass_failure OR x.source_down
           OR x.observed_digest IS DISTINCT FROM x.digest OR x.observed_date IS DISTINCT FROM
              (SELECT starts FROM edition WHERE edition_id=x.edition_id))))
  $fn$;

  CREATE FUNCTION validate_observation() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE
    s course_state; e edition; v revision; f intake; b flow_batch; a flow_attempt;
    prior observation; good boolean; d decision; t timestamptz;
  BEGIN
    SELECT * INTO STRICT s FROM course_state WHERE course_id=NEW.course_id FOR UPDATE;
    SELECT * INTO STRICT e FROM edition WHERE edition_id=NEW.edition_id AND course_id=s.course_id;
    SELECT * INTO STRICT v FROM revision WHERE edition_id=e.edition_id AND revision_no=NEW.revision_no;
    SELECT * INTO STRICT f FROM intake WHERE capture_id=v.capture_id;
    SELECT * INTO STRICT b FROM flow_batch WHERE batch=NEW.batch FOR UPDATE;
    t:=clock_timestamp();
    SELECT * INTO STRICT a FROM flow_attempt WHERE batch=b.batch AND item=NEW.item AND attempt=NEW.attempt;
    IF NOT s.active OR b.phase NOT IN ('running','done') OR b.operator_hash<>NEW.actor
       OR (s.institution_id,s.capture_id,s.url,s.stage_version,v.digest) IS DISTINCT FROM
          (b.institution_id,v.capture_id,NEW.url,v.stage_version,NEW.digest)
       OR b.source_id IS DISTINCT FROM NEW.source_id OR f.source_id<>NEW.source_id OR NEW.status<>a.status
       OR NOT source_valid(NEW.source_id,s.institution_id,s.url,NEW.observed_at)
       OR NOT source_valid(NEW.source_id,s.institution_id,s.url,t)
       OR (NEW.status<>200 AND NEW.matched)
       OR NEW.observed_at>t OR clock_timestamp()>=NEW.valid_until OR NEW.observed_at<>a.observed_at
    THEN RAISE EXCEPTION 'Observación sin contexto vigente'; END IF;
    -- En FG2 la huella observada es la de la captura original, anterior al borrador.
    -- La FK de digest vincula por separado la revisión formada por el editor.
    good:=NEW.status=200 AND NOT NEW.mass_failure AND NEW.matched AND
      NEW.observed_date IS NOT DISTINCT FROM e.starts AND NEW.observed_digest IS NOT DISTINCT FROM
        CASE WHEN NEW.purpose='initial' THEN f.raw_hash ELSE v.digest END;
    NEW.incident_at:=NULL;
    NEW.source_down:=false;
    NEW.agreement:=NULL;
    SELECT * INTO prior FROM observation WHERE source_id=f.source_id AND url=f.url
      AND purpose='monitor' ORDER BY observed_at DESC LIMIT 1;
    IF NEW.purpose='initial' THEN
      IF NOT good OR b.station<>'FG2' OR (f.batch,f.item)<>(b.batch,a.item) OR f.captured_at<>a.observed_at
        OR f.captured_at>v.recorded_at OR f.captured_at<=prior.observed_at OR NEW.valid_until>f.evidence_until
        OR NOT (e.starts=ANY(f.attested_dates)) OR v.state_version<>s.version
        OR NOT EXISTS(SELECT FROM flow_receipt r WHERE r.batch=f.batch AND r.item=f.item AND r.attempt=a.attempt AND r.outcome='recorded')
      THEN RAISE EXCEPTION 'Evidencia inicial discordante'; END IF;
      RETURN NEW;
    END IF;
    PERFORM check_running(b);
    SELECT * INTO d FROM decision WHERE request_id=agreed(e.edition_id);
    IF NOT FOUND OR clock_timestamp()>=d.valid_until OR (d.revision_no,d.digest)<>(v.revision_no,v.digest) OR b.station<>'FG3'
      OR NEW.observed_at<=prior.observed_at OR NEW.observed_at<=d.decided_at
    THEN RAISE EXCEPTION 'Vigilancia sin aprobación exacta'; END IF;
    -- Ambas fechas comparten la incidencia solo mientras siga vigente el mismo conjunto aprobado.
    SELECT sha256(convert_to(string_agg(x.id::text,',' ORDER BY x.id),'UTF8')) INTO STRICT NEW.agreement
      FROM (SELECT agreed(edition_id) id FROM edition WHERE course_id=s.course_id) x;
    IF NEW.agreement IS NULL THEN RAISE EXCEPTION 'Falta acuerdo vigente'; END IF;
    IF prior.agreement=NEW.agreement AND NOT good AND EXISTS(
      SELECT FROM flow_batch x WHERE x.batch=prior.batch AND x.phase IN ('running','done')) THEN NEW.incident_at:=prior.incident_at; END IF;
    IF NOT NEW.mass_failure AND NEW.status IN (404,410) THEN
      NEW.incident_at:=coalesce(NEW.incident_at,NEW.observed_at);
      NEW.source_down:=NEW.observed_at-NEW.incident_at>interval '259200 seconds';
    END IF;
    INSERT INTO flow_receipt(batch,item,attempt,station,institution_id,outcome,round_id)
      VALUES(b.batch,a.item,a.attempt,b.station,b.institution_id,'recorded',NEW.round_id);
    RETURN NEW;
  END $fn$;
  CREATE TRIGGER observation_guard BEFORE INSERT ON observation FOR EACH ROW EXECUTE FUNCTION validate_observation();

  CREATE FUNCTION deactivate_source() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  BEGIN
    IF NOT EXISTS (SELECT FROM decision d WHERE d.request_id=agreed(NEW.edition_id)
      AND d.revision_no=NEW.revision_no AND d.digest=NEW.digest AND clock_timestamp()<d.valid_until)
    THEN RAISE EXCEPTION 'Vigilancia sin aprobación exacta'; END IF;
    UPDATE course_state SET active=false,version=version+1,request_id=NEW.round_id,
      actor=NEW.actor,reason='FG3: ausencia confirmada tras 72 horas'
      WHERE course_id=NEW.course_id AND active AND url=NEW.url;
    IF NOT FOUND OR NOT EXISTS(SELECT FROM editorial_log WHERE request_id=NEW.round_id AND action='source_down')
    THEN RAISE EXCEPTION 'Baja incompleta'; END IF;
    RETURN NULL;
  END $fn$;
  CREATE TRIGGER terminal AFTER INSERT ON observation FOR EACH ROW
    WHEN (NEW.source_down) EXECUTE FUNCTION deactivate_source();

  CREATE FUNCTION immutable() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $fn$
  BEGIN RAISE EXCEPTION 'Evento cerrado'; END $fn$;
  FOREACH obj IN ARRAY ARRAY['fg1_institution_candidate','flow_control','flow_batch','flow_attempt','flow_receipt',
     'source_proposal','intake','stage_result','course_state','edition','revision','observation','decision','editorial_log'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',obj);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',obj);
    EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,anon,authenticated,service_role',obj);
    EXECUTE format('CREATE TRIGGER frozen BEFORE %s ON %I FOR EACH ROW EXECUTE FUNCTION immutable()',
       CASE WHEN obj IN ('course_state','flow_batch','flow_control','source_proposal') THEN 'DELETE' ELSE 'UPDATE OR DELETE' END,obj);
  END LOOP;
  -- El bloqueo se comparte con revisión, retirada y vigilancia. Tras esperar,
  -- READ COMMITTED permite volver a leer la decisión en una consulta nueva.
  CREATE FUNCTION require_offer(approval uuid) RETURNS timestamptz LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE d decision; deadline timestamptz;
  BEGIN
    IF current_setting('transaction_isolation')<>'read committed' THEN RAISE EXCEPTION 'Aislamiento incompatible'; END IF;
    SELECT * INTO STRICT d FROM decision WHERE request_id=approval AND action='approve';
    PERFORM FROM course_state WHERE course_id=d.course_id FOR UPDATE;
    IF NOT FOUND OR agreed(d.edition_id) IS DISTINCT FROM approval OR NOT evidence_current(d.edition_id)
    THEN RAISE EXCEPTION 'Oferta no disponible'; END IF;
    SELECT least(d.valid_until,x.valid_until) INTO STRICT deadline
      FROM observation o LEFT JOIN LATERAL (
        SELECT m.valid_until FROM observation m WHERE m.source_id=o.source_id AND m.url=o.url
          AND m.purpose='monitor' AND m.observed_at>=o.observed_at ORDER BY m.observed_at DESC LIMIT 1
      ) x ON true WHERE o.round_id=d.round_id;
    IF clock_timestamp()>=deadline THEN RAISE EXCEPTION 'Oferta vencida'; END IF;
    RETURN deadline;
  END $fn$;

  -- La decisión es inmutable y resuelve curso, edición, revisión, huella y ronda.
  CREATE FUNCTION guard_contact() RETURNS trigger LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE approval uuid; deadline timestamptz;
  BEGIN
    IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Registro cerrado'; END IF;
    IF TG_TABLE_NAME='information_requests' THEN
      IF TG_OP='INSERT' THEN
        deadline:=require_offer(NEW.decision_id);
        NEW.received_at:=clock_timestamp();
        NEW.send_by:=least(NEW.send_by,deadline);
        IF NEW.attention<>'pending' THEN RAISE EXCEPTION 'Estado inicial incompatible'; END IF;
      ELSIF OLD.attention='closed' OR NEW.attention=OLD.attention OR NEW.attention='pending'
        OR to_jsonb(OLD)-'attention'<>to_jsonb(NEW)-'attention'
      THEN RAISE EXCEPTION 'Solicitud inmutable'; END IF;
    ELSIF TG_OP='INSERT' THEN
      IF NEW.delivery<>'queued' THEN RAISE EXCEPTION 'Aviso inválido'; END IF;
    ELSE
      IF (OLD.event_id,OLD.request_id,OLD.audience) IS DISTINCT FROM (NEW.event_id,NEW.request_id,NEW.audience)
      THEN RAISE EXCEPTION 'Referencia de aviso inmutable'; END IF;
      IF OLD.delivery='queued' AND NEW.delivery='sending' THEN
        SELECT decision_id,send_by INTO STRICT approval,deadline FROM admin_privado.information_requests
          WHERE request_id=NEW.request_id AND attention<>'closed' FOR SHARE;
        deadline:=least(deadline,require_offer(approval));
        NEW.attempted_at:=clock_timestamp();
        IF NEW.attempted_at>=deadline OR NEW.attempt_until>deadline THEN RAISE EXCEPTION 'Fuera de plazo'; END IF;
      ELSIF OLD.delivery='queued' AND NEW.delivery='cancelled' THEN
        NULL;
      ELSIF OLD.delivery IN ('sending','uncertain') AND NEW.delivery IN ('accepted','rejected','uncertain')
        AND OLD.delivery<>NEW.delivery
        AND (NEW.attempt_id,NEW.attempted_at,NEW.attempt_until) IS NOT DISTINCT FROM
            (OLD.attempt_id,OLD.attempted_at,OLD.attempt_until) THEN
        IF NEW.delivery='accepted' THEN NEW.acknowledged_at:=clock_timestamp(); END IF;
      ELSE RAISE EXCEPTION 'Transición de aviso incompatible'; END IF;
    END IF;
    RETURN NEW;
  END $fn$;
  CREATE FUNCTION queue_notices() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $fn$
  BEGIN
    INSERT INTO admin_privado.notification_outbox(request_id,audience)
      VALUES(NEW.request_id,'admin'),(NEW.request_id,'requester');
    IF NOT FOUND OR (SELECT count(*) FROM admin_privado.notification_outbox WHERE request_id=NEW.request_id)<>2
    THEN RAISE EXCEPTION 'Avisos incompletos'; END IF;
    RETURN NULL;
  END $fn$;

  -- Contrato privado. El futuro adaptador coteja externamente el consentimiento y fija el plazo.
  CREATE FUNCTION request_information(id uuid, approval uuid, eid bigint, rev bigint, fingerprint bytea,
      address text, consent text, deadline timestamptz) RETURNS uuid LANGUAGE plpgsql
    SET search_path=pg_catalog,catalogo_privado SET timezone='UTC' AS $fn$
  DECLARE accepted uuid;
  BEGIN
    IF deadline IS NULL OR NOT isfinite(deadline) OR clock_timestamp()>=deadline OR NOT EXISTS(
       SELECT FROM decision d WHERE d.request_id=approval AND d.edition_id=eid
       AND d.revision_no=rev AND d.digest=fingerprint AND d.action='approve')
    THEN RAISE EXCEPTION 'Referencia incompatible'; END IF;
    PERFORM require_offer(approval);
    INSERT INTO admin_privado.information_requests(request_id,decision_id,contact_email,consent_version,send_by)
      VALUES(id,approval,lower(btrim(address)),consent,deadline)
      ON CONFLICT DO NOTHING RETURNING request_id INTO accepted;
    IF accepted IS NULL THEN
      SELECT request_id INTO accepted FROM admin_privado.information_requests
        WHERE decision_id=approval AND contact_email=lower(btrim(address)) AND consent_version=consent;
      IF accepted IS NULL OR EXISTS(SELECT FROM admin_privado.information_requests
          WHERE request_id=id AND request_id<>accepted)
      THEN RAISE EXCEPTION 'Identidad de solicitud incompatible'; END IF;
    END IF;
    RETURN accepted;
  END $fn$;

  REVOKE ALL ON ALL FUNCTIONS IN SCHEMA catalogo_privado FROM PUBLIC,anon,authenticated,service_role;
  -- Solo para definir la FK y los disparadores cruzados dentro de este DO.
  GRANT USAGE ON SCHEMA catalogo_privado TO sm_admin_reader;
  GRANT REFERENCES ON decision TO sm_admin_reader;
  GRANT EXECUTE ON FUNCTION guard_contact(),queue_notices() TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  SET LOCAL search_path=pg_catalog,admin_privado;
  CREATE TABLE admin_privado.information_requests (
    request_id uuid PRIMARY KEY, decision_id uuid NOT NULL REFERENCES catalogo_privado.decision(request_id),
    contact_email text NOT NULL CHECK(length(contact_email)<=254 AND contact_email=lower(contact_email)
      AND contact_email ~ '^[^[:space:]@<>]+@[^[:space:]@<>]+[.][^[:space:]@<>]+$'),
    consent_version text NOT NULL CHECK(consent_version ~ '^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$'),
    received_at timestamptz NOT NULL, send_by timestamptz NOT NULL CHECK(isfinite(send_by) AND send_by>received_at),
    attention text NOT NULL DEFAULT 'pending' CHECK(attention IN ('pending','handling','closed')),
    UNIQUE(decision_id,contact_email)
  );
  CREATE TABLE admin_privado.notification_outbox (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), request_id uuid NOT NULL REFERENCES admin_privado.information_requests,
    audience text NOT NULL CHECK(audience IN ('admin','requester')), UNIQUE(request_id,audience),
    delivery text NOT NULL DEFAULT 'queued' CHECK(delivery IN ('queued','sending','uncertain','accepted','rejected','cancelled')),
    attempt_id uuid UNIQUE, attempted_at timestamptz, attempt_until timestamptz,
    ack_hash bytea UNIQUE CHECK(octet_length(ack_hash)=32), acknowledged_at timestamptz,
    CHECK(num_nonnulls(attempt_id,attempted_at,attempt_until)=CASE WHEN delivery IN ('queued','cancelled') THEN 0 ELSE 3 END),
    CHECK(attempt_until>attempted_at AND isfinite(attempt_until)),
    CHECK(num_nonnulls(ack_hash,acknowledged_at)=CASE WHEN delivery='accepted' THEN 2 ELSE 0 END)
  );
  ALTER TABLE information_requests ENABLE ROW LEVEL SECURITY;
  ALTER TABLE information_requests FORCE ROW LEVEL SECURITY;
  ALTER TABLE notification_outbox ENABLE ROW LEVEL SECURITY;
  ALTER TABLE notification_outbox FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON information_requests,notification_outbox FROM PUBLIC,anon,authenticated,service_role;
  CREATE TRIGGER contact BEFORE INSERT OR UPDATE OR DELETE ON information_requests
    FOR EACH ROW EXECUTE FUNCTION catalogo_privado.guard_contact();
  CREATE TRIGGER notices AFTER INSERT ON information_requests FOR EACH ROW EXECUTE FUNCTION catalogo_privado.queue_notices();
  CREATE TRIGGER delivery BEFORE INSERT OR UPDATE OR DELETE ON notification_outbox
    FOR EACH ROW EXECUTE FUNCTION catalogo_privado.guard_contact();
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=catalogo_privado,pg_catalog;
  REVOKE EXECUTE ON FUNCTION guard_contact(),queue_notices() FROM sm_admin_reader;
  REVOKE REFERENCES ON decision FROM sm_admin_reader;
  REVOKE USAGE ON SCHEMA catalogo_privado FROM sm_admin_reader;
  SET LOCAL search_path=pg_catalog;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner,sm_admin_reader FROM postgres GRANTED BY postgres;
  IF NOT EXISTS (SELECT FROM pg_proc WHERE oid=rpc_id AND proowner='sm_admin_reader'::regrole
            AND proacl IS NOT DISTINCT FROM rpc_acl AND prosecdef)
     OR (SELECT nspacl FROM pg_namespace WHERE nspname='public') IS DISTINCT FROM public_acl
     OR (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM original
     OR EXISTS (SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
         WHERE c.relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace) AND a.grantee<>c.relowner)
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;
  IF EXISTS (SELECT FROM pg_class t CROSS JOIN pg_roles r
        WHERE t.relnamespace IN ('catalogo_privado'::regnamespace,'admin_privado'::regnamespace) AND t.relkind='r'
          AND r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
          AND (has_schema_privilege(r.oid,t.relnamespace,'USAGE,CREATE')
            OR has_table_privilege(r.oid,t.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')))
  THEN RAISE EXCEPTION 'Exposición de catálogo'; END IF;
  CREATE OR REPLACE VIEW public.studiamatch_version_certificacion
    WITH (security_invoker=true, security_barrier=true)
    AS SELECT '20261228045454'::text AS version;
  IF NOT EXISTS (SELECT FROM pg_class WHERE oid=marker AND relacl IS NOT DISTINCT FROM original_acl
      AND reloptions @> ARRAY['security_invoker=true','security_barrier=true'])
  THEN RAISE EXCEPTION 'Deriva del recibo'; END IF;
  EXECUTE inventory INTO actual;
  IF actual IS DISTINCT FROM 'a6b1dedbc60756dcfc0929c8661a0cb80b9b76c5b5d57749fbfc6591e60bf161'
  THEN RAISE EXCEPTION 'Inventario privado incompatible'; END IF;
END
$certificacion$;
