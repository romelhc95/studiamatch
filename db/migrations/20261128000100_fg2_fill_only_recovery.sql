-- FG2 exact-ID fill-only recovery; install only through its own Pro JIT manifest.
-- No backfill, state reset, publication change, provider call, or schedule change.

DO $$
BEGIN
    IF to_regprocedure('private.h2_required_missing_fields(public.courses,jsonb)') IS NULL
       OR to_regprocedure('private.h2_update_course_quality_impl(uuid,text[],jsonb,jsonb,text,text)') IS NULL THEN
        RAISE EXCEPTION 'FG2 fill-only recovery requires the installed h2-quality-v2 helpers';
    END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS public.fg2_fill_only_recovery_requests (
    request_id TEXT PRIMARY KEY,
    manifest_sha256 TEXT NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    candidate_sha TEXT NOT NULL CHECK (candidate_sha ~ '^[0-9a-f]{40}$'),
    course_id UUID NOT NULL REFERENCES public.courses(id) ON DELETE RESTRICT,
    institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE RESTRICT,
    staging_id UUID NOT NULL REFERENCES public.staging_raw(id) ON DELETE RESTRICT,
    cleansed_id UUID NOT NULL REFERENCES public.cleansed_programs(id) ON DELETE RESTRICT,
    enriched_id UUID NOT NULL REFERENCES public.enriched_programs(id) ON DELETE RESTRICT,
    source_content_sha256 TEXT NOT NULL CHECK (source_content_sha256 ~ '^[0-9a-f]{64}$'),
    identity_url_sha256 TEXT NOT NULL CHECK (identity_url_sha256 ~ '^[0-9a-f]{64}$'),
    allowed_fields TEXT[] NOT NULL CHECK (
        cardinality(allowed_fields) BETWEEN 1 AND 4
        AND allowed_fields <@ ARRAY['duration','mode','syllabus','objectives']::TEXT[]
    ),
    entry_snapshot JSONB NOT NULL CHECK (jsonb_typeof(entry_snapshot) = 'object'),
    state TEXT NOT NULL CHECK (state IN ('claimed','applied','partial','no_op','failed')),
    applied_fields TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    provider_used TEXT,
    result_sha256 TEXT CHECK (result_sha256 IS NULL OR result_sha256 ~ '^[0-9a-f]{64}$'),
    failure_code TEXT,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);

ALTER TABLE public.fg2_fill_only_recovery_requests ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.fg2_fill_only_recovery_requests FROM PUBLIC, anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_missing_text(p_value TEXT)
RETURNS BOOLEAN
LANGUAGE SQL
IMMUTABLE
SET search_path = pg_catalog
AS $$
    SELECT p_value IS NULL
        OR btrim(p_value) = ''
        OR lower(btrim(p_value)) IN ('none','null','nan','consultar','a consultar','sin confirmar')
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_object_length(p_value JSONB)
RETURNS INTEGER
LANGUAGE SQL
IMMUTABLE
SET search_path = pg_catalog
AS $$
    SELECT count(*)::INTEGER FROM jsonb_object_keys(p_value)
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_require_service_role()
RETURNS VOID
LANGUAGE plpgsql
STABLE
SET search_path = pg_catalog
AS $$
DECLARE
    claims_text TEXT;
    role_name TEXT;
BEGIN
    role_name := current_setting('request.jwt.claim.role', true);
    IF role_name IS NULL OR role_name = '' THEN
        claims_text := current_setting('request.jwt.claims', true);
        IF claims_text IS NOT NULL AND claims_text <> '' THEN
            role_name := (claims_text::JSONB ->> 'role');
        END IF;
    END IF;
    IF role_name IS DISTINCT FROM 'service_role' THEN
        RAISE EXCEPTION 'fill-only recovery requires service_role';
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_curriculum_text(p_value JSONB)
RETURNS TEXT
LANGUAGE plpgsql
IMMUTABLE
SET search_path = pg_catalog
AS $$
DECLARE
    value JSONB := p_value;
    result TEXT;
BEGIN
    IF value IS NULL OR value = 'null'::JSONB THEN
        RETURN NULL;
    END IF;
    IF jsonb_typeof(value) = 'string' THEN
        result := value #>> '{}';
        IF btrim(result) = '' OR result IN ('{}','[]') THEN
            RETURN NULL;
        END IF;
        BEGIN
            value := result::JSONB;
        EXCEPTION WHEN invalid_text_representation THEN
            RETURN btrim(result);
        END;
    END IF;
    IF jsonb_typeof(value) = 'object' THEN
        IF jsonb_typeof(value->'pilares') = 'array' THEN
            SELECT string_agg('- ' || btrim(CASE WHEN jsonb_typeof(item) = 'string' THEN item #>> '{}' ELSE item::TEXT END), E'\n' ORDER BY ordinality)
              INTO result
              FROM jsonb_array_elements(value->'pilares') WITH ORDINALITY AS items(item, ordinality)
             WHERE jsonb_typeof(item) IN ('string','number','boolean')
               AND btrim(CASE WHEN jsonb_typeof(item) = 'string' THEN item #>> '{}' ELSE item::TEXT END) <> '';
            RETURN result;
        END IF;
        SELECT string_agg(btrim(item #>> '{}'), E'\n' ORDER BY key)
          INTO result
          FROM jsonb_each(value) AS fields(key, item)
         WHERE jsonb_typeof(item) = 'string' AND btrim(item #>> '{}') <> '';
        RETURN result;
    END IF;
    IF jsonb_typeof(value) = 'array' THEN
        SELECT string_agg('- ' || btrim(CASE WHEN jsonb_typeof(item) = 'string' THEN item #>> '{}' ELSE item::TEXT END), E'\n' ORDER BY ordinality)
          INTO result
          FROM jsonb_array_elements(value) WITH ORDINALITY AS items(item, ordinality)
         WHERE jsonb_typeof(item) IN ('string','number','boolean')
           AND btrim(CASE WHEN jsonb_typeof(item) = 'string' THEN item #>> '{}' ELSE item::TEXT END) <> '';
        RETURN result;
    END IF;
    RETURN btrim(CASE WHEN jsonb_typeof(value) = 'string' THEN value #>> '{}' ELSE value::TEXT END);
END;
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_preserved_course(p_row JSONB, p_allowed TEXT[])
RETURNS JSONB
LANGUAGE SQL
IMMUTABLE
SET search_path = pg_catalog
AS $$
    SELECT p_row - p_allowed - ARRAY['updated_at']::TEXT[]
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_preserved_enriched(p_row JSONB, p_allowed TEXT[])
RETURNS JSONB
LANGUAGE plpgsql
IMMUTABLE
SET search_path = pg_catalog
AS $$
DECLARE
    excluded TEXT[] := ARRAY['metadata','updated_at']::TEXT[];
    metadata_value JSONB;
    provenance_value JSONB;
BEGIN
    IF 'duration' = ANY(p_allowed) THEN excluded := array_append(excluded,'duration_text'); END IF;
    IF 'mode' = ANY(p_allowed) THEN excluded := array_append(excluded,'modality'); END IF;
    IF 'syllabus' = ANY(p_allowed) THEN excluded := array_append(excluded,'curriculum_summary'); END IF;
    metadata_value := CASE WHEN jsonb_typeof(p_row->'metadata') = 'object' THEN p_row->'metadata' ELSE '{}'::JSONB END;
    IF 'objectives' = ANY(p_allowed) THEN metadata_value := metadata_value - 'objectives'::TEXT; END IF;
    IF 'mode' = ANY(p_allowed) THEN
        provenance_value := CASE WHEN jsonb_typeof(metadata_value->'field_provenance') = 'object'
            THEN (metadata_value->'field_provenance'::TEXT) - 'modality'::TEXT ELSE '{}'::JSONB END;
        IF provenance_value = '{}'::JSONB THEN
            metadata_value := metadata_value - 'field_provenance';
        ELSE
            metadata_value := jsonb_set(metadata_value,'{field_provenance}',provenance_value,true);
        END IF;
    END IF;
    RETURN (p_row - excluded) || jsonb_build_object('metadata',metadata_value);
END;
$$;

CREATE OR REPLACE FUNCTION private.fg2_fill_only_preserved_editorial(p_row JSONB)
RETURNS JSONB
LANGUAGE SQL
IMMUTABLE
SET search_path = pg_catalog
AS $$
    SELECT jsonb_build_object(
        'editorial_status',p_row->'editorial_status',
        'manual_overrides',COALESCE(p_row->'manual_overrides','{}'::JSONB)
    )
$$;

CREATE OR REPLACE FUNCTION public.fg2_claim_fill_only_recovery(
    p_entry JSONB,
    p_manifest_sha256 TEXT,
    p_candidate_sha TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    entry_keys TEXT[] := ARRAY[
        'request_id','course_id','institution_id','staging_id','cleansed_id','enriched_id',
        'identity_url','identity_url_sha256','source_content_sha256','url_snapshots','url_aliases',
        'allowed_fields','course_target_snapshot','enriched_target_snapshot','manual_overrides_snapshot','field_ownership',
        'modality_provenance_snapshot','editorial_state_version','course_preserved_snapshot',
        'enriched_preserved_snapshot','editorial_preserved_snapshot'
    ];
    v_request_id TEXT;
    v_course_id UUID;
    v_institution_id UUID;
    v_staging_id UUID;
    v_cleansed_id UUID;
    v_enriched_id UUID;
    v_allowed_fields TEXT[];
    v_aliases TEXT[];
    v_snapshot_aliases TEXT[];
    v_identity_url TEXT;
    v_source_hash TEXT;
    v_url_snapshots JSONB;
    v_target_snapshot JSONB;
    v_enriched_target_snapshot JSONB;
    v_overrides_snapshot JSONB;
    v_expected_version INTEGER;
    v_staging public.staging_raw%ROWTYPE;
    v_cleansed public.cleansed_programs%ROWTYPE;
    v_enriched public.enriched_programs%ROWTYPE;
    v_course public.courses%ROWTYPE;
    v_editorial public.course_editorial_state%ROWTYPE;
    v_existing public.fg2_fill_only_recovery_requests%ROWTYPE;
    v_field TEXT;
    v_current_value TEXT;
    v_source_snapshot_value JSONB;
    v_missing_count INTEGER := 0;
    v_alias_count INTEGER;
    v_owner_count INTEGER;
BEGIN
    PERFORM private.fg2_fill_only_require_service_role();
    IF jsonb_typeof(p_entry) <> 'object'
       OR (p_entry - entry_keys) <> '{}'::JSONB
       OR private.fg2_fill_only_object_length(p_entry) <> cardinality(entry_keys)
       OR p_manifest_sha256 IS NULL OR p_manifest_sha256 !~ '^[0-9a-f]{64}$'
       OR p_candidate_sha IS NULL OR p_candidate_sha !~ '^[0-9a-f]{40}$' THEN
        RAISE EXCEPTION 'fill-only request envelope is invalid';
    END IF;

    v_request_id := p_entry->>'request_id';
    IF v_request_id !~ '^FG2-[A-Za-z0-9][A-Za-z0-9._:-]{5,150}$' THEN
        RAISE EXCEPTION 'fill-only request ID is invalid';
    END IF;
    BEGIN v_course_id := (p_entry->>'course_id')::UUID;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only course_id is malformed'; END;
    BEGIN v_institution_id := (p_entry->>'institution_id')::UUID;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only institution_id is malformed'; END;
    BEGIN v_staging_id := (p_entry->>'staging_id')::UUID;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only staging_id is malformed'; END;
    BEGIN v_cleansed_id := (p_entry->>'cleansed_id')::UUID;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only cleansed_id is malformed'; END;
    BEGIN v_enriched_id := (p_entry->>'enriched_id')::UUID;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only enriched_id is malformed'; END;
    v_identity_url := p_entry->>'identity_url';
    v_source_hash := p_entry->>'source_content_sha256';
    v_url_snapshots := p_entry->'url_snapshots';
    v_target_snapshot := p_entry->'course_target_snapshot';
    v_enriched_target_snapshot := p_entry->'enriched_target_snapshot';
    v_overrides_snapshot := p_entry->'manual_overrides_snapshot';
    BEGIN v_expected_version := (p_entry->>'editorial_state_version')::INTEGER;
    EXCEPTION WHEN invalid_text_representation THEN RAISE EXCEPTION 'fill-only editorial state version is malformed'; END;

    IF v_identity_url IS NULL OR v_identity_url !~ '^https?://'
       OR p_entry->>'identity_url_sha256' !~ '^[0-9a-f]{64}$'
       OR encode(sha256(convert_to(v_identity_url,'UTF8')),'hex') <> p_entry->>'identity_url_sha256'
       OR v_source_hash !~ '^[0-9a-f]{64}$'
       OR jsonb_typeof(v_url_snapshots) <> 'object'
       OR (v_url_snapshots - ARRAY['staging','cleansed','enriched','course']) <> '{}'::JSONB
       OR private.fg2_fill_only_object_length(v_url_snapshots) <> 4
       OR jsonb_typeof(p_entry->'url_aliases') <> 'array'
       OR jsonb_typeof(p_entry->'allowed_fields') <> 'array'
       OR jsonb_typeof(v_target_snapshot) <> 'object'
       OR jsonb_typeof(v_enriched_target_snapshot) <> 'object'
       OR jsonb_typeof(v_overrides_snapshot) <> 'object'
       OR jsonb_typeof(p_entry->'course_preserved_snapshot') <> 'object'
       OR jsonb_typeof(p_entry->'enriched_preserved_snapshot') <> 'object'
       OR jsonb_typeof(p_entry->'editorial_preserved_snapshot') <> 'object'
       OR (p_entry->'modality_provenance_snapshot' IS NOT NULL
           AND jsonb_typeof(p_entry->'modality_provenance_snapshot') NOT IN ('object','null'))
       OR jsonb_typeof(p_entry->'field_ownership') <> 'object'
       OR v_expected_version < 1 THEN
        RAISE EXCEPTION 'fill-only identity snapshot is invalid';
    END IF;

    SELECT array_agg(value ORDER BY ordinality)
      INTO v_allowed_fields
      FROM jsonb_array_elements_text(p_entry->'allowed_fields') WITH ORDINALITY AS fields(value, ordinality);
    IF v_allowed_fields IS NULL OR cardinality(v_allowed_fields) NOT BETWEEN 1 AND 4
       OR cardinality(v_allowed_fields) <> cardinality(ARRAY(SELECT DISTINCT unnest(v_allowed_fields)))
       OR NOT (v_allowed_fields <@ ARRAY['duration','mode','syllabus','objectives']::TEXT[])
       OR v_allowed_fields <> ARRAY(SELECT field FROM unnest(ARRAY['duration','mode','syllabus','objectives']::TEXT[]) field WHERE field = ANY(v_allowed_fields))
       OR (v_target_snapshot - v_allowed_fields) <> '{}'::JSONB
       OR private.fg2_fill_only_object_length(v_target_snapshot) <> cardinality(v_allowed_fields)
       OR (v_enriched_target_snapshot - v_allowed_fields) <> '{}'::JSONB
       OR private.fg2_fill_only_object_length(v_enriched_target_snapshot) <> cardinality(v_allowed_fields)
       OR ((p_entry->'field_ownership') - v_allowed_fields) <> '{}'::JSONB
       OR private.fg2_fill_only_object_length(p_entry->'field_ownership') <> cardinality(v_allowed_fields) THEN
        RAISE EXCEPTION 'fill-only field allowlist is invalid';
    END IF;
    FOREACH v_field IN ARRAY v_allowed_fields LOOP
        IF v_overrides_snapshot ? v_field THEN
            RAISE EXCEPTION 'fill-only manifest includes a target editorial override';
        END IF;
        IF p_entry->'field_ownership'->>v_field <> 'hybrid_manual_preferred' THEN
            RAISE EXCEPTION 'fill-only field ownership is not eligible';
        END IF;
        IF NOT private.fg2_fill_only_missing_text(v_target_snapshot->>v_field) THEN
            RAISE EXCEPTION 'fill-only target snapshot is already complete';
        END IF;
    END LOOP;

    SELECT array_agg(value ORDER BY value)
      INTO v_aliases
      FROM jsonb_array_elements_text(p_entry->'url_aliases') AS aliases(value);
    SELECT array_agg(DISTINCT value ORDER BY value)
      INTO v_snapshot_aliases
      FROM jsonb_each_text(v_url_snapshots) AS snapshots(key, value);
    IF v_aliases IS NULL OR cardinality(v_aliases) NOT BETWEEN 1 AND 4
       OR cardinality(v_aliases) <> cardinality(ARRAY(SELECT DISTINCT unnest(v_aliases)))
       OR v_aliases IS DISTINCT FROM v_snapshot_aliases THEN
        RAISE EXCEPTION 'fill-only URL alias set is invalid';
    END IF;

    SELECT * INTO v_existing
      FROM public.fg2_fill_only_recovery_requests r
     WHERE r.request_id = v_request_id
     FOR UPDATE;
    IF FOUND THEN
        IF v_existing.manifest_sha256 <> p_manifest_sha256
           OR v_existing.candidate_sha <> p_candidate_sha
           OR v_existing.course_id <> v_course_id
           OR v_existing.staging_id <> v_staging_id
           OR v_existing.cleansed_id <> v_cleansed_id
           OR v_existing.enriched_id <> v_enriched_id
           OR v_existing.entry_snapshot <> p_entry THEN
            RAISE EXCEPTION 'request ID is already bound to another fill-only payload';
        END IF;
        RETURN jsonb_build_object('status', 'already_consumed', 'state', v_existing.state);
    END IF;

    SELECT * INTO v_staging FROM public.staging_raw r WHERE r.id = v_staging_id FOR UPDATE;
    SELECT * INTO v_cleansed FROM public.cleansed_programs c WHERE c.id = v_cleansed_id FOR UPDATE;
    SELECT * INTO v_enriched FROM public.enriched_programs e WHERE e.id = v_enriched_id FOR UPDATE;
    SELECT * INTO v_course FROM public.courses c WHERE c.id = v_course_id FOR UPDATE;
    SELECT * INTO v_editorial FROM public.course_editorial_state es WHERE es.course_id = v_course_id FOR UPDATE;
    IF v_staging.id IS NULL OR v_cleansed.id IS NULL OR v_enriched.id IS NULL
       OR v_course.id IS NULL OR v_editorial.course_id IS NULL THEN
        RAISE EXCEPTION 'fill-only exact lineage is missing';
    END IF;
    IF v_staging.institution_id <> v_institution_id OR v_cleansed.institution_id <> v_institution_id
       OR v_enriched.institution_id <> v_institution_id OR v_course.institution_id <> v_institution_id
       OR v_cleansed.staging_id <> v_staging_id OR v_enriched.cleansed_id <> v_cleansed_id THEN
        RAISE EXCEPTION 'fill-only exact lineage identity drift';
    END IF;
    IF COALESCE(p_entry->'modality_provenance_snapshot','null'::JSONB)
       IS DISTINCT FROM COALESCE(v_enriched.metadata->'field_provenance'->'modality','null'::JSONB) THEN
        RAISE EXCEPTION 'fill-only modality provenance snapshot drift';
    END IF;
    IF v_staging.url IS DISTINCT FROM v_url_snapshots->>'staging'
       OR v_cleansed.url IS DISTINCT FROM v_url_snapshots->>'cleansed'
       OR v_enriched.url IS DISTINCT FROM v_url_snapshots->>'enriched'
       OR v_course.url IS DISTINCT FROM v_url_snapshots->>'course'
       OR NOT (v_course.url = ANY(v_aliases))
       OR v_staging.status <> 'processed'
       OR v_cleansed.status <> 'enriched'
       OR v_enriched.status <> 'synced'
       OR v_enriched.is_mock_data IS DISTINCT FROM FALSE
       OR COALESCE(v_enriched.provider_used, '') = ''
       OR lower(v_enriched.provider_used) IN ('mock','smart_mock','fixture','fixture-provider')
       OR v_staging.content_hash IS DISTINCT FROM v_source_hash
       OR encode(sha256(convert_to(COALESCE(v_staging.raw_html, ''), 'UTF8')), 'hex') <> v_source_hash THEN
        RAISE EXCEPTION 'fill-only source, URL, state, or provider binding drift';
    END IF;
    IF v_course.is_active IS DISTINCT FROM TRUE OR v_course.is_verified IS DISTINCT FROM TRUE
       OR v_course.last_404_at IS NOT NULL
       OR v_editorial.editorial_status NOT IN ('pending_review','published')
       OR v_editorial.quality_status = 'blocked'
       OR v_editorial.version <> v_expected_version THEN
        RAISE EXCEPTION 'fill-only course or editorial precondition failed';
    END IF;
    IF private.fg2_fill_only_preserved_course(to_jsonb(v_course),v_allowed_fields)
           IS DISTINCT FROM p_entry->'course_preserved_snapshot'
       OR private.fg2_fill_only_preserved_enriched(to_jsonb(v_enriched),v_allowed_fields)
           IS DISTINCT FROM p_entry->'enriched_preserved_snapshot'
       OR private.fg2_fill_only_preserved_editorial(to_jsonb(v_editorial))
           IS DISTINCT FROM p_entry->'editorial_preserved_snapshot'
       OR COALESCE(v_editorial.manual_overrides,'{}'::JSONB) IS DISTINCT FROM v_overrides_snapshot THEN
        RAISE EXCEPTION 'fill-only preserved row or editorial snapshot drift';
    END IF;
    SELECT count(*) INTO v_alias_count
      FROM public.courses c
     WHERE c.institution_id = v_institution_id AND c.url = ANY(v_aliases);
    IF v_alias_count <> 1 OR NOT EXISTS (
        SELECT 1 FROM public.courses c WHERE c.id = v_course_id AND c.institution_id = v_institution_id AND c.url = ANY(v_aliases)
    ) THEN
        RAISE EXCEPTION 'fill-only course URL aliases are ambiguous';
    END IF;
    SELECT count(*) INTO v_owner_count
      FROM public.editorial_field_definitions d
     WHERE d.field_key = ANY(v_allowed_fields)
       AND d.ownership = 'hybrid_manual_preferred';
    IF v_owner_count <> cardinality(v_allowed_fields) THEN
        RAISE EXCEPTION 'fill-only editorial field ownership changed';
    END IF;

    FOREACH v_field IN ARRAY v_allowed_fields LOOP
        CASE v_field
          WHEN 'duration' THEN v_current_value := v_course.duration;
          WHEN 'mode' THEN v_current_value := v_course.mode;
          WHEN 'syllabus' THEN v_current_value := v_course.syllabus;
          WHEN 'objectives' THEN v_current_value := v_course.objectives;
        END CASE;
        IF COALESCE(v_target_snapshot->v_field, 'null'::JSONB) IS DISTINCT FROM COALESCE(to_jsonb(v_current_value), 'null'::JSONB) THEN
            RAISE EXCEPTION 'fill-only target value changed after planning';
        END IF;
        IF v_editorial.manual_overrides ? v_field THEN
            RAISE EXCEPTION 'fill-only target is editorially overridden';
        END IF;
        CASE v_field
          WHEN 'duration' THEN v_source_snapshot_value := to_jsonb(v_enriched.duration_text);
          WHEN 'mode' THEN v_source_snapshot_value := to_jsonb(v_enriched.modality);
          WHEN 'syllabus' THEN v_source_snapshot_value := v_enriched.curriculum_summary;
          WHEN 'objectives' THEN v_source_snapshot_value := v_enriched.metadata->'objectives';
        END CASE;
        IF COALESCE(v_enriched_target_snapshot->v_field, 'null'::JSONB)
             IS DISTINCT FROM COALESCE(v_source_snapshot_value, 'null'::JSONB) THEN
            RAISE EXCEPTION 'fill-only enrichment target snapshot drift';
        END IF;
        SELECT count(*) INTO v_owner_count FROM public.editorial_field_definitions d
         WHERE d.field_key = v_field AND d.ownership = 'hybrid_manual_preferred';
        IF v_owner_count <> 1 THEN
            RAISE EXCEPTION 'fill-only target ownership is not exact';
        END IF;
        IF private.fg2_fill_only_missing_text(v_current_value) THEN
            v_missing_count := v_missing_count + 1;
        END IF;
    END LOOP;
    IF v_missing_count = 0 THEN
        RETURN jsonb_build_object('status', 'no_op_complete', 'enrichment_requests', 0, 'writes', 0);
    END IF;

    INSERT INTO public.fg2_fill_only_recovery_requests (
        request_id, manifest_sha256, candidate_sha, course_id, institution_id,
        staging_id, cleansed_id, enriched_id, source_content_sha256,
        identity_url_sha256, allowed_fields, entry_snapshot, state
    ) VALUES (
        v_request_id, p_manifest_sha256, p_candidate_sha, v_course_id, v_institution_id,
        v_staging_id, v_cleansed_id, v_enriched_id, v_source_hash,
        p_entry->>'identity_url_sha256', v_allowed_fields, p_entry, 'claimed'
    );
    RETURN jsonb_build_object('status', 'claimed', 'request_id', v_request_id, 'enrichment_requests_allowed', 1);
END;
$$;

CREATE OR REPLACE FUNCTION public.fg2_fail_fill_only_recovery(
    p_request_id TEXT,
    p_manifest_sha256 TEXT,
    p_failure_code TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    updated_count INTEGER;
BEGIN
    PERFORM private.fg2_fill_only_require_service_role();
    IF p_failure_code NOT IN ('provider_or_candidate_failure','postflight_failure') THEN
        RAISE EXCEPTION 'fill-only failure category is invalid';
    END IF;
    UPDATE public.fg2_fill_only_recovery_requests r
       SET state = 'failed', failure_code = p_failure_code, finished_at = now()
     WHERE r.request_id = p_request_id AND r.manifest_sha256 = p_manifest_sha256 AND r.state = 'claimed';
    GET DIAGNOSTICS updated_count = ROW_COUNT;
    IF updated_count <> 1 THEN
        RAISE EXCEPTION 'fill-only claim was not uniquely active';
    END IF;
    RETURN jsonb_build_object('status','failed','failure_code',p_failure_code);
END;
$$;

CREATE OR REPLACE FUNCTION public.fg2_read_fill_only_recovery(
    p_request_id TEXT,
    p_manifest_sha256 TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    req public.fg2_fill_only_recovery_requests%ROWTYPE;
BEGIN
    PERFORM private.fg2_fill_only_require_service_role();
    IF p_request_id IS NULL OR p_request_id !~ '^FG2-[A-Za-z0-9][A-Za-z0-9._:-]{5,150}$'
       OR p_manifest_sha256 IS NULL OR p_manifest_sha256 !~ '^[0-9a-f]{64}$' THEN
        RAISE EXCEPTION 'fill-only read identity is invalid';
    END IF;
    SELECT * INTO req FROM public.fg2_fill_only_recovery_requests r
     WHERE r.request_id = p_request_id AND r.manifest_sha256 = p_manifest_sha256;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status','missing','request_id',p_request_id);
    END IF;
    RETURN jsonb_build_object(
        'status',req.state,
        'request_id',req.request_id,
        'manifest_sha256',req.manifest_sha256,
        'candidate_sha',req.candidate_sha,
        'course_id',req.course_id,
        'institution_id',req.institution_id,
        'staging_id',req.staging_id,
        'cleansed_id',req.cleansed_id,
        'enriched_id',req.enriched_id,
        'allowed_fields',to_jsonb(req.allowed_fields),
        'applied_fields',to_jsonb(req.applied_fields),
        'provider_used',req.provider_used,
        'result_sha256',req.result_sha256,
        'failure_code',req.failure_code,
        'claimed_at',req.claimed_at,
        'finished_at',req.finished_at
    );
END;
$$;

CREATE OR REPLACE FUNCTION public.fg2_apply_fill_only_recovery(
    p_request_id TEXT,
    p_manifest_sha256 TEXT,
    p_provider_used TEXT,
    p_course_fields JSONB,
    p_enriched_fields JSONB,
    p_modality_provenance JSONB,
    p_result_sha256 TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    req public.fg2_fill_only_recovery_requests%ROWTYPE;
    staging_row public.staging_raw%ROWTYPE;
    cleansed_row public.cleansed_programs%ROWTYPE;
    enriched_row public.enriched_programs%ROWTYPE;
    course_row public.courses%ROWTYPE;
    editorial_row public.course_editorial_state%ROWTYPE;
    allowed TEXT[];
    actual_fields TEXT[] := ARRAY[]::TEXT[];
    v_applied_fields TEXT[] := ARRAY[]::TEXT[];
    enriched_write_fields TEXT[] := ARRAY[]::TEXT[];
    field_name TEXT;
    current_value TEXT;
    candidate_value TEXT;
    updated_course public.courses%ROWTYPE;
    missing_fields TEXT[];
    source_map JSONB;
    timestamp_map JSONB;
    result_meta JSONB;
    old_course_fields JSONB := '{}'::JSONB;
    new_course_fields JSONB := '{}'::JSONB;
    source_snapshot_value JSONB;
    current_source_value JSONB;
    source_field TEXT;
    now_value TIMESTAMPTZ := now();
    alias_values TEXT[];
    alias_count INTEGER;
    quality_update_needed BOOLEAN := FALSE;
    course_write_count INTEGER := 0;
    final_state TEXT;
BEGIN
    PERFORM private.fg2_fill_only_require_service_role();
    IF p_request_id IS NULL OR p_request_id !~ '^FG2-[A-Za-z0-9][A-Za-z0-9._:-]{5,150}$'
       OR p_manifest_sha256 IS NULL OR p_manifest_sha256 !~ '^[0-9a-f]{64}$'
       OR p_result_sha256 IS NULL OR p_result_sha256 !~ '^[0-9a-f]{64}$'
       OR p_course_fields IS NULL OR jsonb_typeof(p_course_fields) <> 'object'
       OR p_enriched_fields IS NULL OR jsonb_typeof(p_enriched_fields) <> 'object'
       OR p_modality_provenance IS NULL OR jsonb_typeof(p_modality_provenance) <> 'object'
       OR p_provider_used IS NULL OR btrim(p_provider_used) = ''
       OR lower(btrim(p_provider_used)) IN ('mock','smart_mock','fixture','fixture-provider') THEN
        RAISE EXCEPTION 'fill-only provider result envelope is invalid';
    END IF;
    SELECT * INTO req FROM public.fg2_fill_only_recovery_requests r
     WHERE r.request_id = p_request_id FOR UPDATE;
    IF req.request_id IS NULL OR req.manifest_sha256 <> p_manifest_sha256 THEN
        RAISE EXCEPTION 'fill-only request is missing or bound to a different manifest';
    END IF;
    IF req.state IN ('applied','partial','no_op') THEN
        RETURN jsonb_build_object('status',req.state,'course_write_count',0,'logical_write_rows',0);
    END IF;
    IF req.state <> 'claimed' THEN
        RAISE EXCEPTION 'fill-only request is not in a writable claimed state';
    END IF;
    allowed := req.allowed_fields;
    IF (p_course_fields - ARRAY['duration','mode','syllabus','objectives']) <> '{}'::JSONB
       OR NOT (ARRAY(SELECT jsonb_object_keys(p_course_fields)) <@ allowed)
       OR (p_enriched_fields - ARRAY['duration_text','modality','curriculum_summary','objectives']) <> '{}'::JSONB THEN
        RAISE EXCEPTION 'fill-only result contains a field outside its allowlist';
    END IF;
    IF (p_enriched_fields ? 'duration_text' AND NOT (p_course_fields ? 'duration'))
       OR (p_enriched_fields ? 'modality' AND NOT (p_course_fields ? 'mode'))
       OR (p_enriched_fields ? 'curriculum_summary' AND NOT (p_course_fields ? 'syllabus'))
       OR (p_enriched_fields ? 'objectives' AND NOT (p_course_fields ? 'objectives')) THEN
        RAISE EXCEPTION 'fill-only enrichment result is not bound to a course field';
    END IF;
    FOREACH field_name IN ARRAY ARRAY['duration','mode','syllabus','objectives']::TEXT[] LOOP
        IF p_course_fields ? field_name THEN
            candidate_value := p_course_fields->>field_name;
            IF jsonb_typeof(p_course_fields->field_name) <> 'string'
               OR private.fg2_fill_only_missing_text(candidate_value)
               OR length(candidate_value) > 20000 THEN
                RAISE EXCEPTION 'fill-only candidate value is empty, placeholder, or too long';
            END IF;
            actual_fields := array_append(actual_fields,field_name);
        END IF;
    END LOOP;
    IF cardinality(actual_fields) > 0 AND NOT (actual_fields <@ allowed) THEN
        RAISE EXCEPTION 'fill-only result does not match its authorized targets';
    END IF;
    IF cardinality(actual_fields) = 0 AND (
        p_course_fields <> '{}'::JSONB
        OR p_enriched_fields <> '{}'::JSONB
        OR p_modality_provenance <> '{}'::JSONB
    ) THEN
        RAISE EXCEPTION 'empty fill-only result must not carry candidate values';
    END IF;
    IF p_course_fields ? 'mode' THEN
        IF p_course_fields->>'mode' NOT IN ('Presencial','Remoto','Hibrido')
           OR (p_enriched_fields ? 'modality' AND COALESCE(p_enriched_fields->>'modality' NOT IN ('Presencial','Remoto','Híbrido'),true))
           OR p_modality_provenance = '{}'::JSONB
           OR p_modality_provenance->>'cleansed_id' IS DISTINCT FROM req.cleansed_id::TEXT
           OR p_modality_provenance->>'staging_id' IS DISTINCT FROM req.staging_id::TEXT
           OR p_modality_provenance->>'institution_id' IS DISTINCT FROM req.institution_id::TEXT
           OR p_modality_provenance->>'url_sha256' IS DISTINCT FROM
              encode(sha256(convert_to(req.entry_snapshot->'url_snapshots'->>'cleansed','UTF8')),'hex')
           OR (p_enriched_fields ? 'modality' AND p_modality_provenance->>'value' IS DISTINCT FROM p_enriched_fields->>'modality')
           OR p_modality_provenance->>'source' IS NULL
           OR p_modality_provenance->>'source' NOT IN ('provider','cleansed_programs') THEN
            RAISE EXCEPTION 'fill-only modality provenance or value is invalid';
        END IF;
    END IF;
    IF p_course_fields ? 'duration' AND p_enriched_fields->>'duration_text' IS DISTINCT FROM p_course_fields->>'duration' THEN
        RAISE EXCEPTION 'fill-only duration lineage differs from its course value';
    END IF;
    IF p_course_fields ? 'objectives' AND p_enriched_fields->>'objectives' IS DISTINCT FROM p_course_fields->>'objectives' THEN
        RAISE EXCEPTION 'fill-only objectives lineage differs from its course value';
    END IF;
    IF p_course_fields ? 'syllabus' AND p_enriched_fields ? 'curriculum_summary'
       AND private.fg2_fill_only_curriculum_text(p_enriched_fields->'curriculum_summary') IS DISTINCT FROM p_course_fields->>'syllabus' THEN
        RAISE EXCEPTION 'fill-only syllabus lineage differs from its course value';
    END IF;
    IF p_course_fields ? 'syllabus' AND (
        NOT (p_enriched_fields ? 'curriculum_summary')
        OR jsonb_typeof(p_enriched_fields->'curriculum_summary') NOT IN ('object','array','string')
    ) THEN
        RAISE EXCEPTION 'fill-only syllabus lineage is invalid';
    END IF;

    SELECT * INTO staging_row FROM public.staging_raw s WHERE s.id = req.staging_id FOR UPDATE;
    SELECT * INTO cleansed_row FROM public.cleansed_programs c WHERE c.id = req.cleansed_id FOR UPDATE;
    SELECT * INTO enriched_row FROM public.enriched_programs e WHERE e.id = req.enriched_id FOR UPDATE;
    SELECT * INTO course_row FROM public.courses c WHERE c.id = req.course_id FOR UPDATE;
    SELECT * INTO editorial_row FROM public.course_editorial_state es WHERE es.course_id = req.course_id FOR UPDATE;
    IF staging_row.id IS NULL OR cleansed_row.id IS NULL OR enriched_row.id IS NULL
       OR course_row.id IS NULL OR editorial_row.course_id IS NULL THEN
        RAISE EXCEPTION 'fill-only lineage disappeared after provider call';
    END IF;
    IF staging_row.institution_id <> req.institution_id OR cleansed_row.institution_id <> req.institution_id
       OR enriched_row.institution_id <> req.institution_id OR course_row.institution_id <> req.institution_id
       OR cleansed_row.staging_id <> req.staging_id OR enriched_row.cleansed_id <> req.cleansed_id
       OR staging_row.status <> 'processed' OR cleansed_row.status <> 'enriched' OR enriched_row.status <> 'synced'
       OR enriched_row.is_mock_data IS DISTINCT FROM FALSE
       OR staging_row.content_hash <> req.source_content_sha256
       OR encode(sha256(convert_to(COALESCE(staging_row.raw_html,''),'UTF8')),'hex') <> req.source_content_sha256 THEN
        RAISE EXCEPTION 'fill-only source or lineage changed during provider call';
    END IF;
    IF course_row.is_active IS DISTINCT FROM TRUE OR course_row.is_verified IS DISTINCT FROM TRUE
       OR course_row.last_404_at IS NOT NULL
       OR editorial_row.editorial_status NOT IN ('pending_review','published')
       OR editorial_row.quality_status = 'blocked'
       OR editorial_row.version <> (req.entry_snapshot->>'editorial_state_version')::INTEGER THEN
        RAISE EXCEPTION 'fill-only course ownership or editorial state changed during provider call';
    END IF;
    IF private.fg2_fill_only_preserved_course(to_jsonb(course_row),allowed)
           IS DISTINCT FROM req.entry_snapshot->'course_preserved_snapshot'
       OR private.fg2_fill_only_preserved_enriched(to_jsonb(enriched_row),allowed)
           IS DISTINCT FROM req.entry_snapshot->'enriched_preserved_snapshot'
       OR private.fg2_fill_only_preserved_editorial(to_jsonb(editorial_row))
           IS DISTINCT FROM req.entry_snapshot->'editorial_preserved_snapshot'
       OR COALESCE(editorial_row.manual_overrides,'{}'::JSONB)
           IS DISTINCT FROM COALESCE(req.entry_snapshot->'manual_overrides_snapshot','{}'::JSONB) THEN
        RAISE EXCEPTION 'fill-only preserved row or editorial snapshot changed during provider call';
    END IF;
    IF staging_row.url IS DISTINCT FROM req.entry_snapshot->'url_snapshots'->>'staging'
       OR cleansed_row.url IS DISTINCT FROM req.entry_snapshot->'url_snapshots'->>'cleansed'
       OR enriched_row.url IS DISTINCT FROM req.entry_snapshot->'url_snapshots'->>'enriched'
       OR course_row.url IS DISTINCT FROM req.entry_snapshot->'url_snapshots'->>'course' THEN
        RAISE EXCEPTION 'fill-only URL snapshot changed during provider call';
    END IF;
    IF COALESCE(req.entry_snapshot->'modality_provenance_snapshot','null'::JSONB)
       IS DISTINCT FROM COALESCE(enriched_row.metadata->'field_provenance'->'modality','null'::JSONB) THEN
        RAISE EXCEPTION 'fill-only modality provenance changed during provider call';
    END IF;
    SELECT array_agg(value ORDER BY value)
      INTO alias_values
      FROM jsonb_array_elements_text(req.entry_snapshot->'url_aliases') AS aliases(value);
    SELECT count(*) INTO alias_count FROM public.courses c
     WHERE c.institution_id = req.institution_id AND c.url = ANY(alias_values);
    IF alias_count <> 1 OR NOT (course_row.url = ANY(alias_values)) THEN
        RAISE EXCEPTION 'fill-only course URL aliases became ambiguous';
    END IF;

    IF cardinality(actual_fields) = 0 THEN
        IF EXISTS (
            SELECT 1
              FROM unnest(allowed) AS selected(field_name)
             WHERE CASE selected.field_name
                 WHEN 'duration' THEN private.fg2_fill_only_missing_text(course_row.duration)
                 WHEN 'mode' THEN private.fg2_fill_only_missing_text(course_row.mode)
                 WHEN 'syllabus' THEN private.fg2_fill_only_missing_text(course_row.syllabus)
                 WHEN 'objectives' THEN private.fg2_fill_only_missing_text(course_row.objectives)
                 ELSE TRUE
             END
        ) THEN
            RAISE EXCEPTION 'empty fill-only result cannot finalize while an authorized target is missing';
        END IF;
        UPDATE public.fg2_fill_only_recovery_requests r
           SET state='no_op', applied_fields=ARRAY[]::TEXT[], provider_used=p_provider_used,
               result_sha256=p_result_sha256, finished_at=now()
         WHERE r.request_id=p_request_id AND r.state='claimed';
        GET DIAGNOSTICS course_write_count = ROW_COUNT;
        IF course_write_count <> 1 THEN
            RAISE EXCEPTION 'fill-only no-op finalization was not exact-one';
        END IF;
        RETURN jsonb_build_object('status','no_op','course_write_count',0,'logical_write_rows',0,'ledger_write_rows',1);
    END IF;

    FOREACH field_name IN ARRAY actual_fields LOOP
        IF editorial_row.manual_overrides ? field_name THEN
            RAISE EXCEPTION 'fill-only target acquired a manual override';
        END IF;
        CASE field_name
          WHEN 'duration' THEN current_value := course_row.duration;
          WHEN 'mode' THEN current_value := course_row.mode;
          WHEN 'syllabus' THEN current_value := course_row.syllabus;
          WHEN 'objectives' THEN current_value := course_row.objectives;
        END CASE;
        IF COALESCE(req.entry_snapshot->'course_target_snapshot'->field_name,'null'::JSONB)
             IS DISTINCT FROM COALESCE(to_jsonb(current_value),'null'::JSONB) THEN
            IF NOT private.fg2_fill_only_missing_text(current_value) THEN
                -- A concurrent writer filled the field; leave its value intact.
                CONTINUE;
            END IF;
            RAISE EXCEPTION 'fill-only target drifted while remaining incomplete';
        END IF;
        IF NOT private.fg2_fill_only_missing_text(current_value) THEN
            CONTINUE;
        END IF;
        CASE field_name
          WHEN 'duration' THEN
            source_field := 'duration_text';
            current_source_value := to_jsonb(enriched_row.duration_text);
          WHEN 'mode' THEN
            source_field := 'modality';
            current_source_value := to_jsonb(enriched_row.modality);
          WHEN 'syllabus' THEN
            source_field := 'curriculum_summary';
            current_source_value := enriched_row.curriculum_summary;
          WHEN 'objectives' THEN
            source_field := 'objectives';
            current_source_value := enriched_row.metadata->'objectives';
        END CASE;
        source_snapshot_value := req.entry_snapshot->'enriched_target_snapshot'->field_name;
        IF COALESCE(source_snapshot_value,'null'::JSONB) IS DISTINCT FROM COALESCE(current_source_value,'null'::JSONB) THEN
            RAISE EXCEPTION 'fill-only enrichment source changed after claim';
        END IF;
        IF p_enriched_fields ? source_field THEN
            IF NOT private.fg2_fill_only_missing_text(source_snapshot_value #>> '{}') THEN
                RAISE EXCEPTION 'fill-only cannot overwrite a non-empty enrichment source';
            END IF;
            enriched_write_fields := array_append(enriched_write_fields, field_name);
        ELSE
            IF private.fg2_fill_only_missing_text(source_snapshot_value #>> '{}') THEN
                RAISE EXCEPTION 'fill-only candidate has no bound enrichment source';
            END IF;
            IF field_name = 'duration' AND p_course_fields->>'duration' IS DISTINCT FROM enriched_row.duration_text THEN
                RAISE EXCEPTION 'fill-only duration candidate differs from persisted enrichment';
            ELSIF field_name = 'objectives' AND p_course_fields->>'objectives' IS DISTINCT FROM enriched_row.metadata->>'objectives' THEN
                RAISE EXCEPTION 'fill-only objectives candidate differs from persisted enrichment';
            ELSIF field_name = 'mode' AND p_course_fields->>'mode' IS DISTINCT FROM
                (CASE WHEN enriched_row.modality IN ('Hibrido','Híbrido') THEN 'Hibrido' ELSE enriched_row.modality END) THEN
                RAISE EXCEPTION 'fill-only modality candidate differs from persisted enrichment';
            ELSIF field_name = 'mode' AND p_modality_provenance IS DISTINCT FROM enriched_row.metadata->'field_provenance'->'modality' THEN
                RAISE EXCEPTION 'fill-only modality provenance differs from persisted enrichment';
            ELSIF field_name = 'syllabus' AND p_course_fields->>'syllabus' IS DISTINCT FROM private.fg2_fill_only_curriculum_text(enriched_row.curriculum_summary) THEN
                RAISE EXCEPTION 'fill-only syllabus candidate differs from persisted enrichment';
            END IF;
        END IF;
        v_applied_fields := array_append(v_applied_fields,field_name);
    END LOOP;
        IF cardinality(v_applied_fields) = 0 THEN
        UPDATE public.fg2_fill_only_recovery_requests
           SET state='no_op', applied_fields=ARRAY[]::TEXT[], provider_used=p_provider_used,
               result_sha256=p_result_sha256, finished_at=now()
         WHERE request_id=p_request_id;
        RETURN jsonb_build_object('status','no_op','course_write_count',0,'logical_write_rows',0,'ledger_write_rows',1);
    END IF;
    SELECT count(*) INTO alias_count FROM public.editorial_field_definitions d
     WHERE d.field_key = ANY(v_applied_fields) AND d.ownership = 'hybrid_manual_preferred';
    IF alias_count <> cardinality(v_applied_fields) THEN
        RAISE EXCEPTION 'fill-only ownership changed after planning';
    END IF;

    UPDATE public.courses c SET
        duration = CASE WHEN 'duration' = ANY(v_applied_fields) THEN p_course_fields->>'duration' ELSE c.duration END,
        mode = CASE WHEN 'mode' = ANY(v_applied_fields) THEN p_course_fields->>'mode' ELSE c.mode END,
        syllabus = CASE WHEN 'syllabus' = ANY(v_applied_fields) THEN p_course_fields->>'syllabus' ELSE c.syllabus END,
        objectives = CASE WHEN 'objectives' = ANY(v_applied_fields) THEN p_course_fields->>'objectives' ELSE c.objectives END,
        updated_at = now_value
     WHERE c.id = req.course_id
     RETURNING * INTO updated_course;
    GET DIAGNOSTICS course_write_count = ROW_COUNT;
    IF course_write_count <> 1 THEN
        RAISE EXCEPTION 'fill-only course update was not exact-one';
    END IF;

    IF cardinality(enriched_write_fields) > 0 THEN
        UPDATE public.enriched_programs e SET
            duration_text = CASE WHEN 'duration' = ANY(enriched_write_fields) THEN p_enriched_fields->>'duration_text' ELSE e.duration_text END,
            modality = CASE WHEN 'mode' = ANY(enriched_write_fields) THEN p_enriched_fields->>'modality' ELSE e.modality END,
            curriculum_summary = CASE WHEN 'syllabus' = ANY(enriched_write_fields) THEN p_enriched_fields->'curriculum_summary' ELSE e.curriculum_summary END,
            metadata = COALESCE(e.metadata,'{}'::JSONB)
                || CASE WHEN 'objectives' = ANY(enriched_write_fields)
                    THEN jsonb_build_object('objectives',p_enriched_fields->'objectives') ELSE '{}'::JSONB END
                || CASE WHEN 'mode' = ANY(enriched_write_fields)
                    THEN jsonb_build_object('field_provenance',
                        COALESCE(e.metadata->'field_provenance','{}'::JSONB)
                        || jsonb_build_object('modality',p_modality_provenance)) ELSE '{}'::JSONB END,
            updated_at = now_value
         WHERE e.id = req.enriched_id AND e.cleansed_id = req.cleansed_id
           AND e.institution_id = req.institution_id AND e.url = req.entry_snapshot->'url_snapshots'->>'enriched'
           AND e.status = 'synced' AND e.is_mock_data IS FALSE;
        GET DIAGNOSTICS alias_count = ROW_COUNT;
        IF alias_count <> 1 THEN
            RAISE EXCEPTION 'fill-only enrichment update was not exact-one';
        END IF;
    END IF;

    FOREACH field_name IN ARRAY v_applied_fields LOOP
        CASE field_name
          WHEN 'duration' THEN
            old_course_fields := old_course_fields || jsonb_build_object(field_name,req.entry_snapshot->'course_target_snapshot'->field_name);
            new_course_fields := new_course_fields || jsonb_build_object(field_name,p_course_fields->field_name);
          WHEN 'mode' THEN
            old_course_fields := old_course_fields || jsonb_build_object(field_name,req.entry_snapshot->'course_target_snapshot'->field_name);
            new_course_fields := new_course_fields || jsonb_build_object(field_name,p_course_fields->field_name);
          WHEN 'syllabus' THEN
            old_course_fields := old_course_fields || jsonb_build_object(field_name,req.entry_snapshot->'course_target_snapshot'->field_name);
            new_course_fields := new_course_fields || jsonb_build_object(field_name,p_course_fields->field_name);
          WHEN 'objectives' THEN
            old_course_fields := old_course_fields || jsonb_build_object(field_name,req.entry_snapshot->'course_target_snapshot'->field_name);
            new_course_fields := new_course_fields || jsonb_build_object(field_name,p_course_fields->field_name);
        END CASE;
    END LOOP;

    result_meta := jsonb_build_object(
        'request_id',p_request_id,
        'manifest_sha256',p_manifest_sha256,
        'source_content_sha256',req.source_content_sha256,
        'provider_used',p_provider_used,
        'fields',to_jsonb(v_applied_fields),
        'previous_modality_provenance',req.entry_snapshot->'modality_provenance_snapshot',
        'current_modality_provenance',CASE WHEN 'mode' = ANY(enriched_write_fields)
            THEN p_modality_provenance ELSE req.entry_snapshot->'modality_provenance_snapshot' END,
        'result_sha256',p_result_sha256
    );
    INSERT INTO public.course_editorial_audit (
        course_id, action, old_values, new_values, reason, request_id, request_payload_hash
    ) VALUES (
        req.course_id,
        'fg2_fill_only_recovery',
        jsonb_build_object('fields', old_course_fields),
        jsonb_build_object('fields', new_course_fields, 'trace', result_meta),
        'exact-ID fill-only recovery; publication state unchanged',
        p_request_id,
        p_manifest_sha256
    );

    source_map := COALESCE(editorial_row.field_sources,'{}'::JSONB);
    timestamp_map := COALESCE(editorial_row.field_timestamps,'{}'::JSONB);
    FOREACH field_name IN ARRAY v_applied_fields LOOP
        source_map := source_map || jsonb_build_object(field_name,'pipeline');
        timestamp_map := timestamp_map || jsonb_build_object(field_name,to_jsonb(now_value));
        IF field_name IN ('duration','mode') THEN quality_update_needed := TRUE; END IF;
    END LOOP;
    IF quality_update_needed THEN
        missing_fields := private.h2_required_missing_fields(updated_course,COALESCE(editorial_row.manual_overrides,'{}'::JSONB));
        PERFORM private.h2_update_course_quality_impl(
            req.course_id,
            missing_fields,
            source_map,
            timestamp_map,
            p_request_id || ':quality',
            p_manifest_sha256
        );
    ELSE
        UPDATE public.course_editorial_state es
           SET field_sources=source_map,
               field_timestamps=timestamp_map,
               version=es.version+1,
               updated_at=now_value
         WHERE es.course_id=req.course_id AND es.version=editorial_row.version;
        GET DIAGNOSTICS alias_count = ROW_COUNT;
        IF alias_count <> 1 THEN
            RAISE EXCEPTION 'fill-only editorial trace update was not exact-one';
        END IF;
    END IF;
    missing_fields := private.h2_required_missing_fields(updated_course,COALESCE(editorial_row.manual_overrides,'{}'::JSONB));
    final_state := CASE WHEN cardinality(ARRAY(
        SELECT field FROM unnest(allowed) AS fields(field)
        WHERE CASE field
            WHEN 'duration' THEN private.fg2_fill_only_missing_text(updated_course.duration)
            WHEN 'mode' THEN private.fg2_fill_only_missing_text(updated_course.mode)
            WHEN 'syllabus' THEN private.fg2_fill_only_missing_text(updated_course.syllabus)
            WHEN 'objectives' THEN private.fg2_fill_only_missing_text(updated_course.objectives)
            ELSE TRUE END
    )) = 0 THEN 'applied' ELSE 'partial' END;
    UPDATE public.fg2_fill_only_recovery_requests r
       SET state=final_state,
           applied_fields=v_applied_fields,
           provider_used=p_provider_used,
           result_sha256=p_result_sha256,
           finished_at=now()
     WHERE r.request_id=p_request_id AND r.state='claimed';
    GET DIAGNOSTICS alias_count = ROW_COUNT;
    IF alias_count <> 1 THEN
        RAISE EXCEPTION 'fill-only request finalization was not exact-one';
    END IF;
    RETURN jsonb_build_object(
        'status',final_state,
        'course_write_count',course_write_count,
        'applied_fields',to_jsonb(v_applied_fields),
        'quality_missing_fields',to_jsonb(missing_fields),
        'enriched_write_fields',to_jsonb(enriched_write_fields),
        'logical_write_rows',course_write_count
            + CASE WHEN cardinality(enriched_write_fields) > 0 THEN 1 ELSE 0 END
            + 1 + 1 + CASE WHEN quality_update_needed THEN 1 ELSE 0 END + 1
    );
END;
$$;

REVOKE ALL ON FUNCTION private.fg2_fill_only_missing_text(TEXT) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_object_length(JSONB) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_require_service_role() FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_curriculum_text(JSONB) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_preserved_course(JSONB,TEXT[]) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_preserved_enriched(JSONB,TEXT[]) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION private.fg2_fill_only_preserved_editorial(JSONB) FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION public.fg2_claim_fill_only_recovery(JSONB,TEXT,TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.fg2_fail_fill_only_recovery(TEXT,TEXT,TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.fg2_read_fill_only_recovery(TEXT,TEXT) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.fg2_apply_fill_only_recovery(TEXT,TEXT,TEXT,JSONB,JSONB,JSONB,TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.fg2_claim_fill_only_recovery(JSONB,TEXT,TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.fg2_fail_fill_only_recovery(TEXT,TEXT,TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.fg2_read_fill_only_recovery(TEXT,TEXT) TO service_role;
GRANT EXECUTE ON FUNCTION public.fg2_apply_fill_only_recovery(TEXT,TEXT,TEXT,JSONB,JSONB,JSONB,TEXT) TO service_role;

CREATE OR REPLACE FUNCTION public.fg2_fill_only_recovery_schema_contract()
RETURNS JSONB
LANGUAGE SQL
STABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
SELECT jsonb_build_object(
  'schema_version',1,
  'table_exists',to_regclass('public.fg2_fill_only_recovery_requests') IS NOT NULL,
  'table_rls_enabled',COALESCE((SELECT c.relrowsecurity FROM pg_catalog.pg_class c WHERE c.oid=to_regclass('public.fg2_fill_only_recovery_requests')),false),
  'table_has_no_policies',NOT EXISTS (SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=to_regclass('public.fg2_fill_only_recovery_requests')),
  'table_no_direct_role_access',
      NOT has_table_privilege('anon','public.fg2_fill_only_recovery_requests','SELECT')
      AND NOT has_table_privilege('anon','public.fg2_fill_only_recovery_requests','INSERT')
      AND NOT has_table_privilege('authenticated','public.fg2_fill_only_recovery_requests','SELECT')
      AND NOT has_table_privilege('authenticated','public.fg2_fill_only_recovery_requests','INSERT')
      AND NOT has_table_privilege('service_role','public.fg2_fill_only_recovery_requests','SELECT')
      AND NOT has_table_privilege('service_role','public.fg2_fill_only_recovery_requests','INSERT')
      AND NOT has_table_privilege('service_role','public.fg2_fill_only_recovery_requests','UPDATE')
      AND NOT has_table_privilege('service_role','public.fg2_fill_only_recovery_requests','DELETE'),
  'function_count',(SELECT count(*) FROM pg_catalog.pg_proc p WHERE p.oid IN (
      to_regprocedure('public.fg2_claim_fill_only_recovery(jsonb,text,text)'),
      to_regprocedure('public.fg2_apply_fill_only_recovery(text,text,text,jsonb,jsonb,jsonb,text)'),
      to_regprocedure('public.fg2_fail_fill_only_recovery(text,text,text)'),
      to_regprocedure('public.fg2_read_fill_only_recovery(text,text)'))),
  'functions',COALESCE((
      SELECT jsonb_object_agg(p.proname,jsonb_build_object(
          'identity_arguments',pg_catalog.pg_get_function_identity_arguments(p.oid),
          'return_type',pg_catalog.format_type(p.prorettype,NULL),
          'language',l.lanname,
          'volatility',p.provolatile,
          'security_definer',p.prosecdef,
          'search_path',p.proconfig,
          'source',p.prosrc,
          'anon_can_execute',pg_catalog.has_function_privilege('anon',p.oid,'EXECUTE'),
          'authenticated_can_execute',pg_catalog.has_function_privilege('authenticated',p.oid,'EXECUTE'),
          'service_role_can_execute',pg_catalog.has_function_privilege('service_role',p.oid,'EXECUTE')))
        FROM pg_catalog.pg_proc p
        JOIN pg_catalog.pg_language l ON l.oid=p.prolang
       WHERE p.oid IN (
          to_regprocedure('public.fg2_claim_fill_only_recovery(jsonb,text,text)'),
          to_regprocedure('public.fg2_apply_fill_only_recovery(text,text,text,jsonb,jsonb,jsonb,text)'),
          to_regprocedure('public.fg2_fail_fill_only_recovery(text,text,text)'),
          to_regprocedure('public.fg2_read_fill_only_recovery(text,text)'))
  ),'{}'::JSONB),
  'claim_service_role_only',COALESCE(has_function_privilege('service_role','public.fg2_claim_fill_only_recovery(jsonb,text,text)','EXECUTE'),false)
      AND NOT has_function_privilege('anon','public.fg2_claim_fill_only_recovery(jsonb,text,text)','EXECUTE')
      AND NOT has_function_privilege('authenticated','public.fg2_claim_fill_only_recovery(jsonb,text,text)','EXECUTE'),
  'apply_service_role_only',COALESCE(has_function_privilege('service_role','public.fg2_apply_fill_only_recovery(text,text,text,jsonb,jsonb,jsonb,text)','EXECUTE'),false)
      AND NOT has_function_privilege('anon','public.fg2_apply_fill_only_recovery(text,text,text,jsonb,jsonb,jsonb,text)','EXECUTE')
      AND NOT has_function_privilege('authenticated','public.fg2_apply_fill_only_recovery(text,text,text,jsonb,jsonb,jsonb,text)','EXECUTE'),
  'fail_service_role_only',COALESCE(has_function_privilege('service_role','public.fg2_fail_fill_only_recovery(text,text,text)','EXECUTE'),false)
      AND NOT has_function_privilege('anon','public.fg2_fail_fill_only_recovery(text,text,text)','EXECUTE')
      AND NOT has_function_privilege('authenticated','public.fg2_fail_fill_only_recovery(text,text,text)','EXECUTE'),
  'read_service_role_only',COALESCE(has_function_privilege('service_role','public.fg2_read_fill_only_recovery(text,text)','EXECUTE'),false)
      AND NOT has_function_privilege('anon','public.fg2_read_fill_only_recovery(text,text)','EXECUTE')
      AND NOT has_function_privilege('authenticated','public.fg2_read_fill_only_recovery(text,text)','EXECUTE'),
  'schema_contract_service_role_only',COALESCE(has_function_privilege('service_role','public.fg2_fill_only_recovery_schema_contract()','EXECUTE'),false)
      AND NOT has_function_privilege('anon','public.fg2_fill_only_recovery_schema_contract()','EXECUTE')
      AND NOT has_function_privilege('authenticated','public.fg2_fill_only_recovery_schema_contract()','EXECUTE'),
  'helper_service_role_denied',NOT has_function_privilege('service_role','private.fg2_fill_only_missing_text(text)','EXECUTE')
      AND NOT has_function_privilege('service_role','private.fg2_fill_only_curriculum_text(jsonb)','EXECUTE')
      AND NOT has_function_privilege('service_role','private.fg2_fill_only_require_service_role()','EXECUTE')
      AND NOT has_function_privilege('service_role','private.fg2_fill_only_preserved_course(jsonb,text[])','EXECUTE')
      AND NOT has_function_privilege('service_role','private.fg2_fill_only_preserved_enriched(jsonb,text[])','EXECUTE')
      AND NOT has_function_privilege('service_role','private.fg2_fill_only_preserved_editorial(jsonb)','EXECUTE')
  ,
  'quality_dependencies_present',
      to_regprocedure('private.h2_required_missing_fields(public.courses,jsonb)') IS NOT NULL
      AND to_regprocedure('private.h2_update_course_quality_impl(uuid,text[],jsonb,jsonb,text,text)') IS NOT NULL
)
$$;
REVOKE ALL ON FUNCTION public.fg2_fill_only_recovery_schema_contract() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.fg2_fill_only_recovery_schema_contract() TO service_role;

COMMENT ON TABLE public.fg2_fill_only_recovery_requests IS
  'Exact one-shot claims for FG2 fill-only recovery. Service-role RPC only; consumed claims are not replayed.';
COMMENT ON FUNCTION public.fg2_apply_fill_only_recovery(TEXT,TEXT,TEXT,JSONB,JSONB,JSONB,TEXT) IS
  'Atomically fills only still-missing manifest fields after source, lineage, URL, ownership, editorial version and provider revalidation; never changes editorial publication status.';
COMMENT ON FUNCTION public.fg2_read_fill_only_recovery(TEXT,TEXT) IS
  'Read-only service-role projection of one exact fill-only recovery ledger row; the ledger table has no direct role grants.';
