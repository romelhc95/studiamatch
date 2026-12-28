-- Borrador aislado, sin versión de proveedor. El historial instalado termina en 002.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
DO $proposal$
DECLARE
  original pg_auth_members[];
  owner_id oid := 'sm_catalog_owner'::regrole;
BEGIN
  IF current_database()<>'catalog_lab' OR current_setting('listen_addresses')<>''
     OR current_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
     OR (SELECT count(*) FROM pg_roles WHERE rolname='postgres' AND NOT rolsuper AND rolcreaterole)<>1
     OR pg_has_role(owner_id,'SET') OR pg_has_role(owner_id,'USAGE')
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
                     AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace
          AND relkind='r' AND relowner=owner_id AND relrowsecurity AND relforcerowsecurity)<>3
     OR EXISTS (SELECT FROM catalogo_privado.courses)
     OR (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='v'
          AND relowner=owner_id AND reloptions @> ARRAY['security_barrier=true','security_invoker=true'])<>3
     OR to_regprocedure('public.admin_signed_rpc(text,jsonb,text)') IS NULL
  THEN RAISE EXCEPTION 'Se requiere el laboratorio aislado tras 002'; END IF;
  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  IF (SELECT array_agg(version||':'||name||':'||cardinality(statements)||':'||
        encode(sha256(convert_to(statements[1],'UTF8')),'hex') ORDER BY version)
      FROM supabase_migrations.schema_migrations) IS DISTINCT FROM ARRAY[
        '20261227182233:studiamatch_catalogo_inicial:1:499a3fa669b556e3595b31c6199da8c4dac04de1e49820e269289737927fcd23',
        '20261227184704:studiamatch_vistas_invocador:1:0e9aad568f78af8a748c784e62e7e2426129ae4c4f215c38217225480d3cef4f',
        '20261227190040:studiamatch_rol_admin:1:448b83bfc72ef1270674ef25c3d5ee3ca4b08afcf87f5b58d22bd790213a7941'
      ] THEN RAISE EXCEPTION 'Historial previo incompatible'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO original FROM pg_auth_members m;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  -- Una observación sin edición acreditada conserva su UUID de curso y su estado.
  CREATE TABLE catalogo_privado.course_origin (
    course_id uuid PRIMARY KEY REFERENCES catalogo_privado.courses(id),
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[a-f0-9]{64}$'),
    row_sha256 text NOT NULL CHECK (row_sha256 ~ '^[a-f0-9]{64}$'),
    imported_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    is_active boolean NOT NULL,
    editorial_status text NOT NULL CHECK (editorial_status IN ('pending_review','withdrawn')),
    withdrawn_at timestamptz,
    CHECK ((editorial_status='withdrawn')=(withdrawn_at IS NOT NULL)),
    CHECK (withdrawn_at IS NULL OR (isfinite(withdrawn_at) AND NOT is_active))
  );
  CREATE TABLE catalogo_privado.course_editions (
    edition_id uuid PRIMARY KEY,
    course_id uuid NOT NULL REFERENCES catalogo_privado.course_origin(course_id),
    start_date date NOT NULL CHECK (isfinite(start_date)),
    is_active boolean NOT NULL,
    editorial_status text NOT NULL CHECK (editorial_status IN ('pending_review','withdrawn')),
    withdrawn_at timestamptz,
    revision bigint NOT NULL CHECK (revision>0),
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[a-f0-9]{64}$'),
    CHECK ((editorial_status='withdrawn')=(withdrawn_at IS NOT NULL)),
    CHECK (withdrawn_at IS NULL OR (isfinite(withdrawn_at) AND NOT is_active))
  );
  ALTER TABLE catalogo_privado.course_origin ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.course_origin FORCE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.course_editions ENABLE ROW LEVEL SECURITY;
  ALTER TABLE catalogo_privado.course_editions FORCE ROW LEVEL SECURITY;
  REVOKE ALL ON catalogo_privado.course_origin, catalogo_privado.course_editions
    FROM PUBLIC,anon,authenticated,service_role;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM original
     OR EXISTS (SELECT FROM pg_class c, LATERAL aclexplode(c.relacl) a
         WHERE c.relnamespace='catalogo_privado'::regnamespace AND a.grantee<>owner_id)
  THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;
END
$proposal$;
COMMIT;
