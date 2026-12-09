\set ON_ERROR_STOP on
BEGIN;
SET LOCAL request.jwt.claim.role = 'service_role';

DO $$
#variable_conflict use_variable
DECLARE
    institution_id UUID := '20000000-0000-0000-0000-000000000001';
    course_id UUID := 'a1000000-0000-0000-0000-000000000001';
    staging_id UUID := 'a2000000-0000-0000-0000-000000000001';
    cleansed_id UUID := 'a3000000-0000-0000-0000-000000000001';
    enriched_id UUID := 'a4000000-0000-0000-0000-000000000001';
    url_value TEXT := 'https://fill-only.fixture.example/programa/uno';
    html_value TEXT := '<html><body>synthetic fill-only fixture</body></html>';
    source_hash TEXT;
    url_hash TEXT;
    manifest_hash TEXT := repeat('a',64);
    result_hash TEXT := repeat('b',64);
    candidate_sha TEXT := 'd08fd66c157afa7693cb69bf2835eb1123849812';
    request_id TEXT := 'FG2-PG17-FILL-000001';
    allowed_fields TEXT[] := ARRAY['duration','mode','syllabus','objectives'];
    entry JSONB;
    rpc_result JSONB;
    contract JSONB;
    affected INTEGER;
BEGIN
    source_hash := encode(sha256(convert_to(html_value,'UTF8')),'hex');
    url_hash := encode(sha256(convert_to(url_value,'UTF8')),'hex');

    INSERT INTO public.staging_raw (
        id,institution_id,url,canonical_url,effective_url,raw_name,raw_description,
        raw_html,status,content_hash,metadata
    ) VALUES (
        staging_id,institution_id,url_value,url_value,url_value,
        'Synthetic fill-only course','Synthetic source description',html_value,
        'processed',source_hash,'{"fixture_case":"fg2_fill_only_write"}'::JSONB
    );
    INSERT INTO public.cleansed_programs (
        id,staging_id,institution_id,url,canonical_url,effective_url,
        clean_name,clean_description,modality,status,metadata
    ) VALUES (
        cleansed_id,staging_id,institution_id,url_value,url_value,url_value,
        'Synthetic fill-only course','Synthetic source description',NULL,
        'enriched','{"fixture_case":"fg2_fill_only_write"}'::JSONB
    );
    INSERT INTO public.enriched_programs (
        id,cleansed_id,institution_id,url,official_name,duration_text,
        curriculum_summary,modality,status,metadata,provider_used,is_mock_data
    ) VALUES (
        enriched_id,cleansed_id,institution_id,url_value,'Synthetic fill-only course',NULL,
        NULL,NULL,'synced','{"objectives":null,"field_provenance":{}}'::JSONB,
        'local_synthetic_provider',FALSE
    );
    INSERT INTO public.courses (
        id,institution_id,name,slug,url,mode,duration,syllabus,objectives,is_active,is_verified,
        last_404_at,provider_used,is_mock_data
    ) VALUES (
        course_id,institution_id,'Synthetic fill-only course','synthetic-fill-only-one',url_value,
        NULL,NULL,NULL,NULL,TRUE,TRUE,NULL,'local_synthetic_provider',FALSE
    );
    INSERT INTO public.course_editorial_state (
        course_id,editorial_status,quality_status,manual_overrides,missing_fields,
        field_sources,field_timestamps,version
    ) VALUES (
        course_id,'pending_review','pending','{"name":"Editorially preserved title"}'::JSONB,
        ARRAY['duration','mode'],'{"name":"manual"}'::JSONB,
        '{"name":"2026-11-28T00:00:00Z"}'::JSONB,1
    );

    SELECT jsonb_build_object(
        'request_id',request_id,
        'course_id',course_id,
        'institution_id',institution_id,
        'staging_id',staging_id,
        'cleansed_id',cleansed_id,
        'enriched_id',enriched_id,
        'identity_url',url_value,
        'identity_url_sha256',url_hash,
        'source_content_sha256',source_hash,
        'url_snapshots',jsonb_build_object('staging',url_value,'cleansed',url_value,'enriched',url_value,'course',url_value),
        'url_aliases',jsonb_build_array(url_value),
        'allowed_fields',to_jsonb(allowed_fields),
        'course_target_snapshot',jsonb_build_object('duration',NULL,'mode',NULL,'syllabus',NULL,'objectives',NULL),
        'enriched_target_snapshot',jsonb_build_object('duration',NULL,'mode',NULL,'syllabus',NULL,'objectives',NULL),
        'manual_overrides_snapshot',es.manual_overrides,
        'field_ownership',jsonb_build_object('duration','hybrid_manual_preferred','mode','hybrid_manual_preferred','syllabus','hybrid_manual_preferred','objectives','hybrid_manual_preferred'),
        'modality_provenance_snapshot',COALESCE(e.metadata->'field_provenance'->'modality','null'::JSONB),
        'editorial_state_version',es.version,
        'course_preserved_snapshot',private.fg2_fill_only_preserved_course(to_jsonb(c),allowed_fields),
        'enriched_preserved_snapshot',private.fg2_fill_only_preserved_enriched(to_jsonb(e),allowed_fields),
        'editorial_preserved_snapshot',private.fg2_fill_only_preserved_editorial(to_jsonb(es))
    ) INTO entry
      FROM public.courses c
      JOIN public.enriched_programs e ON e.id=enriched_id
      JOIN public.course_editorial_state es ON es.course_id=c.id
     WHERE c.id=course_id;

    rpc_result := public.fg2_claim_fill_only_recovery(entry,manifest_hash,candidate_sha);
    IF rpc_result->>'status' <> 'claimed' THEN RAISE EXCEPTION 'write_fixture_claim_failed: %',rpc_result; END IF;
    rpc_result := public.fg2_claim_fill_only_recovery(entry,manifest_hash,candidate_sha);
    IF rpc_result->>'status' <> 'already_consumed' OR rpc_result->>'state' <> 'claimed' THEN
        RAISE EXCEPTION 'fill_only_claim_replay_not_rejected: %',rpc_result;
    END IF;

    rpc_result := public.fg2_apply_fill_only_recovery(
        request_id,manifest_hash,'local_synthetic_provider',
        '{"duration":"8 meses","mode":"Hibrido","syllabus":"- Módulo 1: analítica","objectives":"Construir modelos"}'::JSONB,
        '{"duration_text":"8 meses","modality":"Híbrido","curriculum_summary":{"pilares":["Módulo 1: analítica"]},"objectives":"Construir modelos"}'::JSONB,
        jsonb_build_object(
            'source','provider','value','Híbrido','staging_id',staging_id,
            'cleansed_id',cleansed_id,'institution_id',institution_id,'url_sha256',url_hash
        ),
        result_hash
    );
    IF rpc_result->>'status' <> 'applied'
       OR (rpc_result->>'course_write_count')::INTEGER <> 1
       OR rpc_result->'applied_fields' <> to_jsonb(allowed_fields) THEN
        RAISE EXCEPTION 'fill_only_rpc_write_failed: %',rpc_result;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.courses c
         WHERE c.id=course_id AND c.duration='8 meses' AND c.mode='Hibrido'
           AND c.syllabus='- Módulo 1: analítica' AND c.objectives='Construir modelos'
           AND c.name='Synthetic fill-only course'
    ) THEN RAISE EXCEPTION 'fill_only_course_values_or_identity_mismatch'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.enriched_programs e
         WHERE e.id=enriched_id AND e.duration_text='8 meses' AND e.modality='Híbrido'
           AND e.curriculum_summary->'pilares' = '["Módulo 1: analítica"]'::JSONB
           AND e.metadata->>'objectives'='Construir modelos'
           AND e.metadata->'field_provenance'->'modality'->>'source'='provider'
           AND e.metadata->'field_provenance'->'modality'->>'url_sha256'=url_hash
    ) THEN RAISE EXCEPTION 'fill_only_enrichment_or_modality_provenance_mismatch'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.course_editorial_state es
         WHERE es.course_id=course_id AND es.editorial_status='pending_review'
           AND es.manual_overrides='{"name":"Editorially preserved title"}'::JSONB
           AND es.field_sources->>'name'='manual'
    ) THEN RAISE EXCEPTION 'fill_only_editorial_gate_or_override_changed'; END IF;
    IF EXISTS (SELECT 1 FROM public.courses_public_effective WHERE id=course_id) THEN
        RAISE EXCEPTION 'fill_only_recovery_published_course';
    END IF;
    SELECT count(*) INTO affected FROM public.course_editorial_audit a
     WHERE a.course_id=course_id AND a.action='fg2_fill_only_recovery' AND a.request_id=request_id;
    IF affected <> 1 THEN RAISE EXCEPTION 'fill_only_audit_not_exactly_one'; END IF;
    rpc_result := public.fg2_read_fill_only_recovery(request_id,manifest_hash);
    IF rpc_result->>'status' <> 'applied' OR rpc_result->>'result_sha256' <> result_hash THEN
        RAISE EXCEPTION 'fill_only_read_ledger_mismatch: %',rpc_result;
    END IF;

    contract := public.fg2_fill_only_recovery_schema_contract();
    IF contract->>'schema_version' <> '1'
       OR contract->>'table_exists' <> 'true'
       OR contract->>'table_rls_enabled' <> 'true'
       OR contract->>'table_has_no_policies' <> 'true'
       OR contract->>'table_no_direct_role_access' <> 'true'
       OR contract->>'claim_service_role_only' <> 'true'
       OR contract->>'apply_service_role_only' <> 'true'
       OR contract->>'fail_service_role_only' <> 'true'
       OR contract->>'read_service_role_only' <> 'true'
       OR contract->>'quality_dependencies_present' <> 'true' THEN
        RAISE EXCEPTION 'fill_only_schema_contract_failed: %',contract;
    END IF;
    RAISE NOTICE 'phase=fg2_fill_only_rpc_write|result=PASS|fields=4|lineage=exact|modality_provenance=preserved|editorial=pending_review|public=0|audit=1';

    -- A completed concurrent fill is finalized without invoking a provider,
    -- creating an audit row, or overwriting that concurrent value.
    course_id := 'a1000000-0000-0000-0000-000000000002';
    staging_id := 'a2000000-0000-0000-0000-000000000002';
    cleansed_id := 'a3000000-0000-0000-0000-000000000002';
    enriched_id := 'a4000000-0000-0000-0000-000000000002';
    url_value := 'https://fill-only.fixture.example/programa/dos';
    html_value := '<html><body>synthetic concurrent fill fixture</body></html>';
    source_hash := encode(sha256(convert_to(html_value,'UTF8')),'hex');
    url_hash := encode(sha256(convert_to(url_value,'UTF8')),'hex');
    request_id := 'FG2-PG17-FILL-000002';
    allowed_fields := ARRAY['objectives'];
    manifest_hash := repeat('c',64);
    result_hash := repeat('e',64);

    INSERT INTO public.staging_raw (id,institution_id,url,canonical_url,effective_url,raw_html,status,content_hash,metadata)
    VALUES (staging_id,institution_id,url_value,url_value,url_value,html_value,'processed',source_hash,'{"fixture_case":"fg2_fill_only_noop"}'::JSONB);
    INSERT INTO public.cleansed_programs (id,staging_id,institution_id,url,canonical_url,effective_url,status,metadata)
    VALUES (cleansed_id,staging_id,institution_id,url_value,url_value,url_value,'enriched','{"fixture_case":"fg2_fill_only_noop"}'::JSONB);
    INSERT INTO public.enriched_programs (id,cleansed_id,institution_id,url,official_name,status,metadata,provider_used,is_mock_data)
    VALUES (enriched_id,cleansed_id,institution_id,url_value,'Synthetic concurrent course','synced','{"objectives":null,"field_provenance":{}}'::JSONB,'local_synthetic_provider',FALSE);
    INSERT INTO public.courses (id,institution_id,name,slug,url,objectives,is_active,is_verified,provider_used,is_mock_data)
    VALUES (course_id,institution_id,'Synthetic concurrent course','synthetic-fill-only-two',url_value,NULL,TRUE,TRUE,'local_synthetic_provider',FALSE);
    INSERT INTO public.course_editorial_state (course_id,editorial_status,quality_status,manual_overrides,missing_fields,field_sources,field_timestamps,version)
    VALUES (course_id,'pending_review','pending','{}'::JSONB,ARRAY['objectives'],'{}'::JSONB,'{}'::JSONB,1);

    SELECT jsonb_build_object(
        'request_id',request_id,'course_id',course_id,'institution_id',institution_id,
        'staging_id',staging_id,'cleansed_id',cleansed_id,'enriched_id',enriched_id,
        'identity_url',url_value,'identity_url_sha256',url_hash,'source_content_sha256',source_hash,
        'url_snapshots',jsonb_build_object('staging',url_value,'cleansed',url_value,'enriched',url_value,'course',url_value),
        'url_aliases',jsonb_build_array(url_value),'allowed_fields',to_jsonb(allowed_fields),
        'course_target_snapshot',jsonb_build_object('objectives',NULL),
        'enriched_target_snapshot',jsonb_build_object('objectives',NULL),
        'manual_overrides_snapshot',es.manual_overrides,
        'field_ownership',jsonb_build_object('objectives','hybrid_manual_preferred'),
        'modality_provenance_snapshot',COALESCE(e.metadata->'field_provenance'->'modality','null'::JSONB),
        'editorial_state_version',es.version,
        'course_preserved_snapshot',private.fg2_fill_only_preserved_course(to_jsonb(c),allowed_fields),
        'enriched_preserved_snapshot',private.fg2_fill_only_preserved_enriched(to_jsonb(e),allowed_fields),
        'editorial_preserved_snapshot',private.fg2_fill_only_preserved_editorial(to_jsonb(es))
    ) INTO entry
      FROM public.courses c JOIN public.enriched_programs e ON e.id=enriched_id
      JOIN public.course_editorial_state es ON es.course_id=c.id
     WHERE c.id=course_id;
    rpc_result := public.fg2_claim_fill_only_recovery(entry,manifest_hash,candidate_sha);
    IF rpc_result->>'status' <> 'claimed' THEN RAISE EXCEPTION 'concurrent_fill_fixture_claim_failed: %',rpc_result; END IF;
    UPDATE public.courses SET objectives='Concurrent editorial fill' WHERE id=course_id;
    rpc_result := public.fg2_apply_fill_only_recovery(
        request_id,manifest_hash,'local_no_provider_needed','{}'::JSONB,'{}'::JSONB,'{}'::JSONB,result_hash
    );
    IF rpc_result->>'status' <> 'no_op'
       OR (rpc_result->>'course_write_count')::INTEGER <> 0
       OR NOT EXISTS (SELECT 1 FROM public.courses WHERE id=course_id AND objectives='Concurrent editorial fill')
       OR EXISTS (SELECT 1 FROM public.course_editorial_audit a WHERE a.course_id=course_id AND a.request_id=request_id)
       OR (public.fg2_read_fill_only_recovery(request_id,manifest_hash)->>'status') <> 'no_op' THEN
        RAISE EXCEPTION 'fill_only_concurrent_complete_noop_failed: %',rpc_result;
    END IF;
    RAISE NOTICE 'phase=fg2_fill_only_concurrent_noop|result=PASS|course_write=0|provider=not_started|concurrent_value=preserved';

    PERFORM set_config('request.jwt.claim.role','authenticated',TRUE);
    BEGIN
        PERFORM public.fg2_read_fill_only_recovery(request_id,manifest_hash);
        RAISE EXCEPTION 'EXPECTED_ROLE_DENIAL_ASSERTION_FAILURE';
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM='EXPECTED_ROLE_DENIAL_ASSERTION_FAILURE' THEN RAISE; END IF;
        IF SQLERRM NOT LIKE '%requires service_role%' THEN RAISE; END IF;
    END;
    PERFORM set_config('request.jwt.claim.role','service_role',TRUE);
    RAISE NOTICE 'phase=fg2_fill_only_security|result=PASS|role=service_role_only|table_direct_grants=0';
END
$$;

ROLLBACK;
SELECT 'phase=fg2_fill_only_fixture|result=PASS|database=ephemeral_pg17|transaction=rolled_back|production=untouched';
