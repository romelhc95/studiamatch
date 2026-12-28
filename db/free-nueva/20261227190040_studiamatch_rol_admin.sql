-- Candidato PG17 posterior a 001. Sin usuarios, membresías, factores ni claves.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';

DO $install$
DECLARE
  memberships pg_auth_members[];
  original_acl aclitem[];
  extensions_acl aclitem[];
  hmac_acl aclitem[];
  hmac_id oid;
  helper_id oid;
  owner_id oid;
  entry oid;
  api record;
  matches boolean;
  -- Misma matriz en el catálogo existente y en las tres tablas nuevas.
  -- pg_read_all_data aporta USAGE y SELECT a postgres incluso sin ACL explícita.
  profile CURSOR (ns oid) FOR
    WITH principals AS (
      SELECT oid, rolname='postgres' AS managed
      FROM pg_roles WHERE NOT rolsuper AND rolname IN ('postgres','anon','authenticated','service_role',
        'authenticator','supabase_realtime_admin','supabase_storage_admin')
    ), objects AS (
      SELECT oid,relowner,relacl FROM pg_class WHERE relnamespace=ns AND relkind='r'
    )
    SELECT (SELECT count(*) FROM principals)=7 AND (SELECT count(*) FROM objects)=3
      AND (SELECT count(*) FROM pg_auth_members
           WHERE member='postgres'::regrole AND roleid='pg_read_all_data'::regrole)=1
      AND EXISTS (SELECT FROM pg_auth_members WHERE member='postgres'::regrole
           AND roleid='pg_read_all_data'::regrole AND grantor='supabase_admin'::regrole
           AND admin_option AND inherit_option AND set_option)
      AND NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid='pg_read_all_data'::regrole
           AND member<>'postgres'::regrole AND pg_has_role('postgres',member,'MEMBER'))
      AND NOT EXISTS (SELECT FROM pg_roles WHERE NOT rolsuper AND
           pg_has_role(oid,'authenticated','USAGE') IS DISTINCT FROM (rolname IN ('postgres','authenticated')))
      AND NOT EXISTS (SELECT FROM principals p WHERE
           pg_has_role(p.oid,'pg_read_all_data','MEMBER') IS DISTINCT FROM p.managed
        OR pg_has_role(p.oid,'pg_read_all_data','USAGE') IS DISTINCT FROM p.managed
        OR pg_has_role(p.oid,'pg_read_all_data','SET') IS DISTINCT FROM p.managed
        OR pg_has_role(p.oid,'pg_write_all_data','MEMBER')
        OR pg_has_role(p.oid,'pg_write_all_data','USAGE')
        OR pg_has_role(p.oid,'pg_write_all_data','SET')
        OR has_schema_privilege(p.oid,ns,'USAGE') IS DISTINCT FROM p.managed
        OR has_schema_privilege(p.oid,ns,'CREATE,USAGE WITH GRANT OPTION'))
      AND NOT EXISTS (SELECT FROM principals p CROSS JOIN objects c WHERE
           has_table_privilege(p.oid,c.oid,'SELECT') IS DISTINCT FROM p.managed
        OR has_table_privilege(p.oid,c.oid,'SELECT WITH GRANT OPTION,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
      AND NOT EXISTS (SELECT FROM pg_namespace n, LATERAL aclexplode(n.nspacl) a
                      WHERE n.oid=ns AND a.grantee<>n.nspowner)
      AND NOT EXISTS (SELECT FROM objects c, LATERAL aclexplode(c.relacl) a WHERE a.grantee<>c.relowner)
      AND NOT EXISTS (SELECT FROM pg_attribute a JOIN objects c ON c.oid=a.attrelid WHERE a.attacl IS NOT NULL);
BEGIN
  IF current_setting('server_version_num')::int / 10000 <> 17
     OR current_user <> 'postgres' OR current_user <> session_user
     OR current_setting('role') <> 'none' OR current_setting('createrole_self_grant') <> ''
     OR NOT EXISTS (SELECT FROM pg_roles r JOIN pg_database d ON d.datdba=r.oid
       WHERE r.rolname=current_user AND NOT r.rolsuper AND r.rolcreaterole AND r.rolbypassrls
         AND d.datname=current_database())
     OR NOT EXISTS (SELECT FROM pg_namespace WHERE nspname='public' AND nspowner='pg_database_owner'::regrole)
     OR to_regrole('sm_admin_reader') IS NOT NULL OR to_regnamespace('admin_privado') IS NOT NULL
     OR EXISTS (SELECT FROM pg_proc WHERE pronamespace='public'::regnamespace
                AND proname IN ('admin_signed_rpc','admin_current_user_role'))
     OR (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='v'
         AND relname IN ('courses_public_effective','categories','institutions')
         AND relowner='sm_catalog_owner'::regrole AND reloptions @> ARRAY['security_invoker=true','security_barrier=true']) <> 3
     OR (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace
         AND relkind='r' AND relrowsecurity AND relforcerowsecurity AND relowner='sm_catalog_owner'::regrole) <> 3
  THEN RAISE EXCEPTION 'Se requiere la base inicial aislada y el administrador previsto'; END IF;

  -- El instalador no crea extensiones, no altera Auth ni cambia sus permisos.
  IF NOT has_schema_privilege('extensions','USAGE') THEN RAISE EXCEPTION 'Falta acceso a extensiones'; END IF;
  IF NOT EXISTS (SELECT FROM pg_attribute WHERE attrelid='auth.users'::regclass
       AND attname='id' AND atttypid='uuid'::regtype AND NOT attisdropped)
     OR NOT has_schema_privilege('auth','USAGE')
     OR NOT has_column_privilege('auth.users','id','REFERENCES')
     OR NOT EXISTS (SELECT FROM pg_depend d JOIN pg_extension e ON d.refobjid=e.oid
       WHERE d.classid='pg_proc'::regclass AND d.refclassid='pg_extension'::regclass
         AND d.objid='extensions.hmac(bytea,bytea,text)'::regprocedure
         AND d.deptype='e' AND e.extname='pgcrypto')
     OR NOT has_schema_privilege('authenticated','public','USAGE')
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated' AND NOT rolcanlogin
                     AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole)
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='authenticator' AND rolcanlogin
                     AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole AND NOT rolinherit)
     OR NOT pg_has_role('authenticator','authenticated','SET')
     OR pg_has_role('authenticator','authenticated','USAGE')
  THEN RAISE EXCEPTION 'Faltan prerrequisitos de Auth, PostgREST o pgcrypto'; END IF;

  OPEN profile('catalogo_privado'::regnamespace);
  FETCH profile INTO matches;
  CLOSE profile;
  IF matches IS NOT TRUE THEN RAISE EXCEPTION 'Perfil de lectura gestionada incompatible'; END IF;

  hmac_id := 'extensions.hmac(bytea,bytea,text)'::regprocedure;
  SELECT nspacl INTO extensions_acl FROM pg_namespace WHERE nspname='extensions';
  SELECT proacl INTO hmac_acl FROM pg_proc WHERE oid=hmac_id;
  SELECT array_agg(m ORDER BY m.oid) INTO memberships FROM pg_auth_members m;
  SELECT nspacl INTO original_acl FROM pg_namespace WHERE nspname='public';
  CREATE ROLE sm_admin_reader NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
  owner_id := 'sm_admin_reader'::regrole;
  IF has_schema_privilege(owner_id,'extensions','USAGE,CREATE')
     OR NOT has_function_privilege(owner_id,hmac_id,'EXECUTE')
     OR has_function_privilege(owner_id,hmac_id,'EXECUTE WITH GRANT OPTION')
     OR has_schema_privilege(owner_id,'public','CREATE')
     OR has_database_privilege(owner_id,current_database(),'CREATE')
  THEN RAISE EXCEPTION 'Dependencias o permisos del propietario incompatibles'; END IF;
  GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  CREATE SCHEMA admin_privado AUTHORIZATION sm_admin_reader;
  GRANT USAGE, CREATE ON SCHEMA public TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  REVOKE ALL ON SCHEMA admin_privado FROM PUBLIC, anon, authenticated, service_role;
  -- Solo postgres usa su facultad REFERENCES ya existente. No se transfiere al lector.
  GRANT USAGE, CREATE ON SCHEMA admin_privado TO postgres;
  SET LOCAL ROLE NONE;
  CREATE TABLE admin_privado.memberships (
    user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    active boolean NOT NULL DEFAULT false,
    account_status text CHECK (account_status='ready'),
    role text NOT NULL CHECK (role='admin')
  );
  ALTER TABLE admin_privado.memberships OWNER TO sm_admin_reader;

  -- postgres resuelve el OID de pgcrypto al crear el cuerpo SQL estándar.
  -- El invocador conserva su EXECUTE original sin poder resolver nombres en extensions.
  CREATE FUNCTION admin_privado.hmac_sha256(bytea, bytea)
    RETURNS bytea LANGUAGE SQL SECURITY INVOKER STRICT
    SET search_path=pg_catalog, pg_temp
    RETURN extensions.hmac($1, $2, 'sha256'::text);
  REVOKE ALL ON FUNCTION admin_privado.hmac_sha256(bytea,bytea)
    FROM PUBLIC, anon, authenticated, service_role;
  ALTER FUNCTION admin_privado.hmac_sha256(bytea,bytea) OWNER TO sm_admin_reader;
  SET LOCAL ROLE sm_admin_reader;
  GRANT EXECUTE ON FUNCTION admin_privado.hmac_sha256(bytea,bytea) TO sm_admin_reader;
  helper_id := 'admin_privado.hmac_sha256(bytea,bytea)'::regprocedure;
  REVOKE USAGE, CREATE ON SCHEMA admin_privado FROM postgres;

  CREATE TABLE admin_privado.signing_keys (
    key_id text PRIMARY KEY CHECK (key_id ~ '^[A-Za-z0-9._-]{1,32}$'),
    project_ref text NOT NULL CHECK (project_ref ~ '^[a-z]{20}$'),
    secret text NOT NULL CHECK (secret ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(created_at)),
    valid_until timestamptz NOT NULL CHECK (isfinite(valid_until) AND valid_until > created_at)
  );
  CREATE TABLE admin_privado.used_nonces (
    nonce uuid PRIMARY KEY,
    expires_at timestamptz NOT NULL CHECK (isfinite(expires_at))
  );
  CREATE INDEX ON admin_privado.used_nonces(expires_at);
  REVOKE ALL ON ALL TABLES IN SCHEMA admin_privado FROM PUBLIC, anon, authenticated, service_role;
  ALTER TABLE admin_privado.memberships ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.memberships FORCE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.signing_keys ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.signing_keys FORCE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.used_nonces ENABLE ROW LEVEL SECURITY;
  ALTER TABLE admin_privado.used_nonces FORCE ROW LEVEL SECURITY;
  CREATE POLICY role_read ON admin_privado.memberships FOR SELECT TO sm_admin_reader USING (true);
  CREATE POLICY key_read ON admin_privado.signing_keys FOR SELECT TO sm_admin_reader USING (true);
  CREATE POLICY nonce_read ON admin_privado.used_nonces FOR SELECT TO sm_admin_reader USING (true);
  CREATE POLICY nonce_use ON admin_privado.used_nonces FOR INSERT TO sm_admin_reader WITH CHECK (true);
  CREATE POLICY nonce_expire ON admin_privado.used_nonces FOR DELETE TO sm_admin_reader
    USING (expires_at <= clock_timestamp());

  CREATE FUNCTION public.admin_signed_rpc(p_rpc_name text, p_args jsonb, p_signed_payload text)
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
    -- La única escritura interna consume una petición firmada, incluso si no hay rol activo.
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
    THEN RETURN 'admin'; END IF;
    RETURN NULL;
  END
  $rpc$;

  REVOKE ALL ON FUNCTION public.admin_signed_rpc(text,jsonb,text) FROM PUBLIC, anon, authenticated, service_role;
  GRANT EXECUTE ON FUNCTION public.admin_signed_rpc(text,jsonb,text) TO authenticated;
  SET LOCAL ROLE NONE;
  REVOKE USAGE, CREATE ON SCHEMA public FROM sm_admin_reader;
  REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;

  entry := 'public.admin_signed_rpc(text,jsonb,text)'::regprocedure;
  IF has_schema_privilege(owner_id,'extensions','USAGE,CREATE')
     OR NOT has_function_privilege(owner_id,hmac_id,'EXECUTE')
     OR has_function_privilege(owner_id,hmac_id,'EXECUTE WITH GRANT OPTION')
     OR (SELECT nspacl FROM pg_namespace WHERE nspname='extensions') IS DISTINCT FROM extensions_acl
     OR (SELECT proacl FROM pg_proc WHERE oid=hmac_id) IS DISTINCT FROM hmac_acl
     OR NOT EXISTS (SELECT FROM pg_proc p JOIN pg_language l ON p.prolang=l.oid
                    WHERE p.oid=helper_id AND p.proowner=owner_id AND NOT p.prosecdef
                      AND l.lanname='sql' AND p.prosqlbody IS NOT NULL)
     OR NOT EXISTS (SELECT FROM pg_depend WHERE classid='pg_proc'::regclass AND objid=helper_id
                    AND refclassid='pg_proc'::regclass AND refobjid=hmac_id AND deptype='n')
     OR NOT has_function_privilege(owner_id,helper_id,'EXECUTE')
     OR EXISTS (SELECT FROM pg_proc p, LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                WHERE p.oid=helper_id AND (a.grantee<>owner_id OR a.grantor<>owner_id OR a.is_grantable))
  THEN RAISE EXCEPTION 'Dependencia privada de pgcrypto incompatible'; END IF;
  IF current_user<>session_user OR current_setting('role')<>'none'
     OR (SELECT nspacl FROM pg_namespace WHERE nspname='public') IS DISTINCT FROM original_acl
     OR (SELECT array_agg(m ORDER BY m.oid) FROM pg_auth_members m WHERE roleid<>owner_id)
        IS DISTINCT FROM memberships
     OR (SELECT count(*) FROM pg_auth_members WHERE roleid=owner_id)<>1
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                    AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR NOT EXISTS (SELECT FROM pg_proc WHERE oid=entry AND proowner=owner_id AND prosecdef)
     OR EXISTS (SELECT FROM pg_proc p, LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
                WHERE p.oid=entry AND a.grantee<>owner_id AND (a.grantee<>'authenticated'::regrole
                      OR a.privilege_type<>'EXECUTE' OR a.is_grantable))
     OR EXISTS (SELECT FROM pg_namespace n, LATERAL aclexplode(n.nspacl) a
                WHERE n.nspname='admin_privado' AND a.grantee<>owner_id)
     OR EXISTS (SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
                WHERE c.relnamespace='admin_privado'::regnamespace AND a.grantee<>owner_id)
     OR (SELECT count(*) FROM pg_class WHERE relnamespace='admin_privado'::regnamespace
         AND relowner=owner_id AND relkind='r' AND relrowsecurity AND relforcerowsecurity)<>3
  THEN RAISE EXCEPTION 'Deriva de permisos de instalación'; END IF;
  FOR api IN SELECT oid,rolname FROM pg_roles WHERE NOT rolsuper AND oid<>owner_id LOOP
    IF pg_has_role(api.oid,owner_id,'SET') OR pg_has_role(api.oid,owner_id,'USAGE')
       OR has_function_privilege(api.oid,helper_id,'EXECUTE,EXECUTE WITH GRANT OPTION')
       OR has_function_privilege(api.oid,entry,'EXECUTE') IS DISTINCT FROM (api.rolname IN ('authenticated','postgres'))
       OR has_function_privilege(api.oid,entry,'EXECUTE WITH GRANT OPTION')
    THEN RAISE EXCEPTION 'Alcance efectivo incompatible'; END IF;
  END LOOP;
  OPEN profile('catalogo_privado'::regnamespace);
  FETCH profile INTO matches;
  CLOSE profile;
  IF matches IS NOT TRUE THEN RAISE EXCEPTION 'Deriva de lectura de catálogo'; END IF;
  OPEN profile('admin_privado'::regnamespace);
  FETCH profile INTO matches;
  CLOSE profile;
  IF matches IS NOT TRUE THEN RAISE EXCEPTION 'Alcance efectivo incompatible'; END IF;
END
$install$;
COMMIT;
