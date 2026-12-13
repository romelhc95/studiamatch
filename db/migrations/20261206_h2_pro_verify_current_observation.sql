-- Correct the H2 verification contract without rewriting the historical
-- capture migration or mutating courses, editorial rows, or cohort membership.
DO $$
DECLARE
    _expected_count INTEGER;
    _expected_digest TEXT;
    _actual_count INTEGER;
    _actual_digest TEXT;
    _distinct_expected_counts INTEGER;
    _distinct_expected_digests INTEGER;
    _metadata_mismatches INTEGER;
BEGIN
    IF to_regclass('private.h2_legacy_public_course_cohort') IS NULL THEN
        RAISE EXCEPTION 'H2 historical verification requires the immutable legacy cohort';
    END IF;
    IF to_regclass('public.courses_public_effective') IS NULL THEN
        RAISE EXCEPTION 'H2 historical verification requires courses_public_effective';
    END IF;

    SELECT count(*),
           min(snapshot_expected_count),
           min(snapshot_ids_sha256),
           count(DISTINCT snapshot_expected_count),
           count(DISTINCT snapshot_ids_sha256),
           count(*) FILTER (
               WHERE snapshot_expected_count IS DISTINCT FROM (
                         SELECT min(snapshot_expected_count)
                         FROM private.h2_legacy_public_course_cohort
                     )
                  OR snapshot_ids_sha256 IS DISTINCT FROM (
                         SELECT min(snapshot_ids_sha256)
                         FROM private.h2_legacy_public_course_cohort
                     )
           )
      INTO _actual_count, _expected_count, _expected_digest,
           _distinct_expected_counts, _distinct_expected_digests,
           _metadata_mismatches
      FROM private.h2_legacy_public_course_cohort;

    SELECT 'sha256:' || encode(
               sha256(convert_to(string_agg(course_id::TEXT, ',' ORDER BY course_id::TEXT), 'UTF8')),
               'hex'
           )
      INTO _actual_digest
      FROM private.h2_legacy_public_course_cohort;

    IF _actual_count <= 0
       OR _expected_count IS DISTINCT FROM _actual_count
       OR _distinct_expected_counts <> 1
       OR _distinct_expected_digests <> 1
       OR _metadata_mismatches <> 0
       OR _expected_digest IS DISTINCT FROM _actual_digest THEN
        RAISE EXCEPTION 'H2 frozen cohort metadata is inconsistent; no verification replacement applied';
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION private.h2_verify_expand_compat_impl(
    p_expected_count INTEGER,
    p_expected_cohort_digest TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    historical_cohort_count INTEGER;
    historical_cohort_digest TEXT;
    cohort_metadata_mismatch_count INTEGER;
    current_eligible_count INTEGER;
    current_eligible_digest TEXT;
    expected_effective_count INTEGER;
    expected_effective_digest TEXT;
    effective_count INTEGER;
    effective_digest TEXT;
    missing_count INTEGER;
    unexpected_count INTEGER;
    new_eligible_not_strict_public_count INTEGER;
    inactive_frozen_legacy_count INTEGER;
    public_column_count INTEGER;
    private_column_count INTEGER;
    view_is_security_invoker BOOLEAN;
    rls_tables_count INTEGER;
    direct_courses_public BOOLEAN;
BEGIN
    IF p_expected_count IS NULL OR p_expected_count <= 0 THEN
        RAISE EXCEPTION 'p_expected_count must be positive';
    END IF;
    IF p_expected_cohort_digest IS NULL OR p_expected_cohort_digest !~ '^sha256:[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'p_expected_cohort_digest must use sha256:<64 hex chars>';
    END IF;

    SELECT count(*),
           'sha256:' || encode(
               sha256(convert_to(string_agg(course_id::TEXT, ',' ORDER BY course_id::TEXT), 'UTF8')),
               'hex'
           ),
           count(*) FILTER (
               WHERE snapshot_expected_count IS DISTINCT FROM p_expected_count
                  OR snapshot_ids_sha256 IS DISTINCT FROM p_expected_cohort_digest
           )
      INTO historical_cohort_count, historical_cohort_digest, cohort_metadata_mismatch_count
      FROM private.h2_legacy_public_course_cohort;

    IF historical_cohort_count <> p_expected_count
       OR historical_cohort_digest IS DISTINCT FROM p_expected_cohort_digest
       OR cohort_metadata_mismatch_count <> 0 THEN
        RAISE EXCEPTION 'H2 historical cohort mismatch: count %, digest %, metadata mismatches %',
            historical_cohort_count, historical_cohort_digest, cohort_metadata_mismatch_count;
    END IF;

    WITH current_eligible AS (
        SELECT c.id,
               es.editorial_status,
               es.quality_status,
               es.availability_status,
               EXISTS (
                   SELECT 1
                   FROM private.h2_legacy_public_course_cohort cohort
                   WHERE cohort.course_id = c.id
               ) AS is_legacy_public
        FROM public.courses c
        LEFT JOIN public.course_editorial_state es ON es.course_id = c.id
        WHERE c.is_active IS TRUE
          AND c.is_verified IS TRUE
          AND EXISTS (
              SELECT 1
              FROM public.institution_site_profiles p
              WHERE p.institution_id = c.institution_id
                AND p.production_enabled IS TRUE
                AND COALESCE(p.notes, '') <> 'DB_AS_CODE_RELEASE_CANARY'
          )
          AND (c.url IS NULL OR c.url NOT LIKE 'https://canary.invalid/%')
    ),
    current_summary AS (
        SELECT count(*)::INTEGER AS row_count,
               'sha256:' || encode(
                   sha256(convert_to(COALESCE(string_agg(id::TEXT, ',' ORDER BY id::TEXT), ''), 'UTF8')),
                   'hex'
               ) AS ids_digest
        FROM current_eligible
    ),
    expected_effective AS (
        SELECT id
        FROM current_eligible
        WHERE (editorial_status = 'published'
               AND quality_status = 'complete'
               AND availability_status = 'available')
           OR is_legacy_public
    ),
    expected_effective_summary AS (
        SELECT count(*)::INTEGER AS row_count,
               'sha256:' || encode(
                   sha256(convert_to(COALESCE(string_agg(id::TEXT, ',' ORDER BY id::TEXT), ''), 'UTF8')),
                   'hex'
               ) AS ids_digest
        FROM expected_effective
    ),
    effective AS (
        SELECT id FROM public.courses_public_effective
    ),
    effective_summary AS (
        SELECT count(*)::INTEGER AS row_count,
               'sha256:' || encode(
                   sha256(convert_to(COALESCE(string_agg(id::TEXT, ',' ORDER BY id::TEXT), ''), 'UTF8')),
                   'hex'
               ) AS ids_digest
        FROM effective
    )
    SELECT current_summary.row_count,
           current_summary.ids_digest,
           expected_effective_summary.row_count,
           expected_effective_summary.ids_digest,
           effective_summary.row_count,
           effective_summary.ids_digest,
           (SELECT count(*)::INTEGER
              FROM expected_effective expected
             WHERE NOT EXISTS (SELECT 1 FROM effective actual WHERE actual.id = expected.id)),
           (SELECT count(*)::INTEGER
              FROM effective actual
             WHERE NOT EXISTS (SELECT 1 FROM expected_effective expected WHERE expected.id = actual.id)),
           (SELECT count(*)::INTEGER
              FROM current_eligible eligible
             WHERE NOT eligible.is_legacy_public
               AND NOT (eligible.editorial_status = 'published'
                        AND eligible.quality_status = 'complete'
                        AND eligible.availability_status = 'available')),
           (SELECT count(*)::INTEGER
              FROM private.h2_legacy_public_course_cohort cohort
              JOIN public.courses c ON c.id = cohort.course_id
             WHERE c.is_active IS NOT TRUE)
      INTO current_eligible_count, current_eligible_digest,
           expected_effective_count, expected_effective_digest,
           effective_count, effective_digest, missing_count, unexpected_count,
           new_eligible_not_strict_public_count, inactive_frozen_legacy_count
      FROM current_summary, expected_effective_summary, effective_summary;

    IF missing_count <> 0
       OR unexpected_count <> 0
       OR effective_count <> expected_effective_count
       OR effective_digest IS DISTINCT FROM expected_effective_digest THEN
        RAISE EXCEPTION 'H2 current effective visibility mismatch: missing %, unexpected %, expected %, observed %',
            missing_count, unexpected_count, expected_effective_count, effective_count;
    END IF;

    SELECT count(*)::INTEGER
      INTO public_column_count
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'courses_public_effective';

    SELECT count(*)::INTEGER
      INTO private_column_count
      FROM information_schema.columns
     WHERE table_schema = 'public'
       AND table_name = 'courses_public_effective'
       AND column_name IN (
           'editorial_status', 'quality_status', 'missing_fields', 'field_sources',
           'field_timestamps', 'manual_overrides', 'manual_start_date', 'is_sponsored',
           'sponsored_priority', 'sponsorship_label', 'lead_cta_enabled',
           'availability_status', 'published_at', 'archived_at', 'manual_updated_at',
           'manual_updated_by', 'editorial_updated_at'
       );

    SELECT COALESCE('security_invoker=true' = ANY(c.reloptions), false)
      INTO view_is_security_invoker
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'public'
       AND c.relname = 'courses_public_effective';

    SELECT count(*)::INTEGER
      INTO rls_tables_count
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'public'
       AND c.relname IN ('editorial_field_definitions', 'course_editorial_state', 'course_editorial_audit')
       AND c.relrowsecurity IS TRUE;

    SELECT has_table_privilege('anon', 'public.courses', 'SELECT')
       AND has_table_privilege('authenticated', 'public.courses', 'SELECT')
      INTO direct_courses_public;

    IF public_column_count <> 28 OR private_column_count <> 0 OR view_is_security_invoker IS NOT TRUE THEN
        RAISE EXCEPTION 'H2 public view contract mismatch: columns %, private %, security_invoker %',
            public_column_count, private_column_count, view_is_security_invoker;
    END IF;
    IF rls_tables_count <> 3 THEN
        RAISE EXCEPTION 'H2 RLS contract mismatch: %/3 tables have RLS', rls_tables_count;
    END IF;
    IF direct_courses_public IS NOT TRUE THEN
        RAISE EXCEPTION 'H2 expand must preserve direct public courses reads until contract';
    END IF;

    RETURN jsonb_build_object(
        'historical_cohort_count', historical_cohort_count,
        'cohort_count', historical_cohort_count,
        'cohort_digest', historical_cohort_digest,
        'cohort_metadata_mismatch_count', cohort_metadata_mismatch_count,
        'current_eligible_count', current_eligible_count,
        'eligible_count', current_eligible_count,
        'current_eligible_digest', current_eligible_digest,
        'expected_effective_count', expected_effective_count,
        'expected_effective_digest', expected_effective_digest,
        'effective_count', effective_count,
        'effective_digest', effective_digest,
        'missing_count', missing_count,
        'unexpected_count', unexpected_count,
        'new_eligible_not_strict_public_count', new_eligible_not_strict_public_count,
        'inactive_frozen_legacy_count', inactive_frozen_legacy_count,
        'public_column_count', public_column_count,
        'private_column_count', private_column_count,
        'security_invoker', view_is_security_invoker,
        'rls_tables_count', rls_tables_count,
        'direct_courses_public', direct_courses_public
    );
END;
$$;

CREATE OR REPLACE FUNCTION public.h2_verify_expand_compat(
    p_expected_count INTEGER,
    p_expected_cohort_digest TEXT
)
RETURNS JSONB
LANGUAGE sql
STABLE
SET search_path = pg_catalog, pg_temp
AS $$
    SELECT private.h2_verify_expand_compat_impl(p_expected_count, p_expected_cohort_digest);
$$;

REVOKE ALL ON FUNCTION private.h2_verify_expand_compat_impl(INTEGER, TEXT) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.h2_verify_expand_compat(INTEGER, TEXT) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION private.h2_verify_expand_compat_impl(INTEGER, TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.h2_verify_expand_compat(INTEGER, TEXT) TO service_role;

COMMENT ON FUNCTION private.h2_verify_expand_compat_impl(INTEGER, TEXT) IS
    'Verifies the immutable H2 historical cohort separately from current eligibility and editorial visibility.';
