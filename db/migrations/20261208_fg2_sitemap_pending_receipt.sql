ALTER TABLE public.staging_raw
    ADD COLUMN fg2_sitemap_pending_receipt jsonb
    CHECK (
        fg2_sitemap_pending_receipt IS NULL
        OR jsonb_typeof(fg2_sitemap_pending_receipt) = 'object'
    );

COMMENT ON COLUMN public.staging_raw.fg2_sitemap_pending_receipt IS
    'Scheduled sitemap receipt written atomically with a pending staging promotion.';

CREATE OR REPLACE FUNCTION public.fg2_sitemap_continuation_schema_contract()
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
SELECT jsonb_build_object(
    'schema_version', 1,
    'windows_table_exists', to_regclass('public.fg2_sitemap_windows') IS NOT NULL,
    'windows_state_nullable_jsonb', EXISTS (
        SELECT 1
          FROM pg_attribute AS a
         WHERE a.attrelid = to_regclass('public.fg2_sitemap_windows')
           AND a.attname = 'state'
           AND a.atttypid = 'pg_catalog.jsonb'::regtype
           AND a.attnotnull IS FALSE
           AND a.attnum > 0
           AND a.attisdropped IS FALSE
    ),
    'windows_id_primary_key', EXISTS (
        SELECT 1
          FROM pg_constraint AS c
         WHERE c.conrelid = to_regclass('public.fg2_sitemap_windows')
           AND c.contype = 'p'
           AND c.conkey = ARRAY[(
               SELECT a.attnum
                 FROM pg_attribute AS a
                WHERE a.attrelid = c.conrelid
                  AND a.attname = 'id'
                  AND a.attnum > 0
                  AND a.attisdropped IS FALSE
           )]::smallint[]
    ),
    'windows_id_institution_fk_cascade', EXISTS (
        SELECT 1
          FROM pg_constraint AS c
         WHERE c.conrelid = to_regclass('public.fg2_sitemap_windows')
           AND c.confrelid = to_regclass('public.institutions')
           AND c.contype = 'f'
           AND c.confdeltype = 'c'
           AND c.conkey = ARRAY[(
               SELECT a.attnum
                 FROM pg_attribute AS a
                WHERE a.attrelid = c.conrelid
                  AND a.attname = 'id'
                  AND a.attnum > 0
                  AND a.attisdropped IS FALSE
           )]::smallint[]
    ),
    'windows_rls_enabled', COALESCE((
        SELECT c.relrowsecurity
          FROM pg_class AS c
         WHERE c.oid = to_regclass('public.fg2_sitemap_windows')
    ), FALSE),
    'windows_service_policy_exact', (
        SELECT count(*) = 1 AND bool_and(
            p.polcmd = '*'
            AND p.polroles = ARRAY[(SELECT r.oid FROM pg_roles AS r WHERE r.rolname = 'service_role')]::oid[]
            AND pg_get_expr(p.polqual, p.polrelid) = 'true'
            AND pg_get_expr(p.polwithcheck, p.polrelid) = 'true'
        )
          FROM pg_policy AS p
         WHERE p.polrelid = to_regclass('public.fg2_sitemap_windows')
    ),
    'windows_service_role_select', has_table_privilege('service_role', 'public.fg2_sitemap_windows', 'SELECT'),
    'windows_service_role_insert', has_table_privilege('service_role', 'public.fg2_sitemap_windows', 'INSERT'),
    'windows_service_role_update', has_table_privilege('service_role', 'public.fg2_sitemap_windows', 'UPDATE'),
    'windows_service_role_delete', has_table_privilege('service_role', 'public.fg2_sitemap_windows', 'DELETE'),
    'windows_anon_no_table_access', NOT (
        has_table_privilege('anon', 'public.fg2_sitemap_windows', 'SELECT')
        OR has_table_privilege('anon', 'public.fg2_sitemap_windows', 'INSERT')
        OR has_table_privilege('anon', 'public.fg2_sitemap_windows', 'UPDATE')
        OR has_table_privilege('anon', 'public.fg2_sitemap_windows', 'DELETE')
    ),
    'windows_authenticated_no_table_access', NOT (
        has_table_privilege('authenticated', 'public.fg2_sitemap_windows', 'SELECT')
        OR has_table_privilege('authenticated', 'public.fg2_sitemap_windows', 'INSERT')
        OR has_table_privilege('authenticated', 'public.fg2_sitemap_windows', 'UPDATE')
        OR has_table_privilege('authenticated', 'public.fg2_sitemap_windows', 'DELETE')
    ),
    'receipt_nullable_jsonb', EXISTS (
        SELECT 1
          FROM pg_attribute AS a
         WHERE a.attrelid = to_regclass('public.staging_raw')
           AND a.attname = 'fg2_sitemap_pending_receipt'
           AND a.atttypid = 'pg_catalog.jsonb'::regtype
           AND a.attnotnull IS FALSE
           AND a.attnum > 0
           AND a.attisdropped IS FALSE
    ),
    'receipt_object_check_validated', EXISTS (
        SELECT 1
          FROM pg_constraint AS c
         WHERE c.conrelid = to_regclass('public.staging_raw')
           AND c.contype = 'c'
           AND c.convalidated
           AND regexp_replace(lower(pg_get_expr(c.conbin, c.conrelid)), '[[:space:]]', '', 'g') =
               '((fg2_sitemap_pending_receiptisnull)or(jsonb_typeof(fg2_sitemap_pending_receipt)=''object''::text))'
    ),
    'function', (
        SELECT jsonb_build_object(
            'identity_arguments', pg_get_function_identity_arguments(p.oid),
            'return_type', pg_get_function_result(p.oid),
            'language', l.lanname,
            'volatility', p.provolatile,
            'security_definer', p.prosecdef,
            'search_path', p.proconfig,
            'anon_can_execute', has_function_privilege('anon', p.oid, 'EXECUTE'),
            'authenticated_can_execute', has_function_privilege('authenticated', p.oid, 'EXECUTE'),
            'service_role_can_execute', has_function_privilege('service_role', p.oid, 'EXECUTE'),
            'source', p.prosrc
        )
          FROM pg_proc AS p
          JOIN pg_language AS l ON l.oid = p.prolang
         WHERE p.oid = to_regprocedure('public.fg2_sitemap_continuation_schema_contract()')
    )
);
$function$;

REVOKE ALL ON FUNCTION public.fg2_sitemap_continuation_schema_contract() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.fg2_sitemap_continuation_schema_contract() TO service_role;
