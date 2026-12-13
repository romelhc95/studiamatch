\set ON_ERROR_STOP on
DO $$
DECLARE
  _institution uuid := '25000000-0000-0000-0000-000000000001';
  _selected uuid := '45000000-0000-0000-0000-000000000001';
  _alias uuid := '45000000-0000-0000-0000-000000000002';
  _new_stage uuid;
BEGIN
  IF (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution) <> 11
     OR (SELECT count(DISTINCT id) FROM public.staging_raw WHERE institution_id = _institution) <> 11
     OR (SELECT count(*) FROM public.staging_raw WHERE institution_id = _institution AND status = 'processed') <> 11
     OR (SELECT count(*) FROM public.cleansed_programs WHERE institution_id = _institution) <> 11
     OR (SELECT count(DISTINCT staging_id) FROM public.cleansed_programs WHERE institution_id = _institution) <> 11
     OR (SELECT count(*) FROM public.enriched_programs WHERE institution_id = _institution) <> 11
     OR (SELECT count(DISTINCT cleansed_id) FROM public.enriched_programs WHERE institution_id = _institution) <> 11
     OR (SELECT count(*) FROM public.courses WHERE institution_id = _institution) <> 11
     OR (SELECT count(DISTINCT id) FROM public.courses WHERE institution_id = _institution) <> 11 THEN
    RAISE EXCEPTION 'scheduled_alias_second_window_duplicate_or_missing_lineage';
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id = _selected AND institution_id = _institution AND status = 'processed'
      AND url = 'https://synthetic-alias.example/programas/oferta'
      AND raw_html LIKE '%Oferta sintética actualizada%'
  ) OR NOT EXISTS (
    SELECT 1 FROM public.staging_raw
    WHERE id = _alias AND institution_id = _institution AND status = 'processed'
      AND url = 'https://synthetic-alias.example/programas/oferta-legacy/'
      AND raw_html = '<html><body><h1>Oferta previa alias</h1></body></html>'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_original_holder_or_alias_changed';
  END IF;

  FOREACH _new_stage IN ARRAY ARRAY[
    (SELECT id FROM public.staging_raw WHERE institution_id = _institution AND url = 'https://synthetic-alias.example/programas/extra-07'),
    (SELECT id FROM public.staging_raw WHERE institution_id = _institution AND url = 'https://synthetic-alias.example/programas/extra-08')
  ] LOOP
    IF _new_stage IS NULL OR NOT EXISTS (
      SELECT 1 FROM public.staging_raw
      WHERE id = _new_stage AND status = 'processed'
        AND raw_html LIKE '%Oferta sintética extra%'
    ) OR NOT EXISTS (
      SELECT 1 FROM public.cleansed_programs
      WHERE staging_id = _new_stage AND institution_id = _institution AND status = 'enriched'
    ) OR NOT EXISTS (
      SELECT 1 FROM public.enriched_programs e
      JOIN public.cleansed_programs c ON c.id = e.cleansed_id
      WHERE c.staging_id = _new_stage AND e.institution_id = _institution AND e.status = 'synced'
    ) THEN
      RAISE EXCEPTION 'scheduled_alias_second_window_downstream_lineage_missing';
    END IF;
  END LOOP;
  IF (SELECT count(*) FROM public.courses WHERE institution_id = _institution AND is_active IS FALSE) <> 11 THEN
    RAISE EXCEPTION 'scheduled_alias_second_window_course_count_changed';
  END IF;

  IF EXISTS (SELECT 1 FROM public.courses_public_effective WHERE institution_id = _institution) THEN
    RAISE EXCEPTION 'scheduled_alias_second_window_published_by_default';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.course_editorial_state
    WHERE course_id = '75000000-0000-0000-0000-000000000001'
      AND editorial_status = 'pending_review'
      AND manual_overrides->>'name' = 'Título manual sintético preservado'
  ) OR NOT EXISTS (
    SELECT 1 FROM public.course_editorial_state
    WHERE course_id = '75000000-0000-0000-0000-000000000002'
      AND editorial_status = 'pending_review'
      AND manual_overrides->>'name' = 'Título manual histórico del alias'
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_second_window_editorial_state_changed';
  END IF;

  IF EXISTS (
    SELECT 1 FROM public.fg2_sitemap_windows
    WHERE id = _institution AND state IS NOT NULL
  ) THEN
    RAISE EXCEPTION 'scheduled_alias_second_window_checkpoint_not_completed';
  END IF;
END;
$$;
SELECT 'phase=scheduled_alias_window_2_postflight|result=PASS|staging=11|cleansed=11|enriched=11|courses=11|resumed=2|alias=preserved|duplicates=0|editorial=pending_review|public=0|checkpoint=complete' AS result;
