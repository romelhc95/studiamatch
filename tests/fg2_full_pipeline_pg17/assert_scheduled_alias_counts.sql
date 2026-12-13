\set ON_ERROR_STOP on

DO $$
DECLARE
  _staging integer := current_setting('fg2.fixture_expected_staging')::integer;
  _cleansed integer := current_setting('fg2.fixture_expected_cleansed')::integer;
  _enriched integer := current_setting('fg2.fixture_expected_enriched')::integer;
  _courses integer := current_setting('fg2.fixture_expected_courses')::integer;
BEGIN
  IF (SELECT count(*) FROM public.staging_raw) <> _staging
     OR (SELECT count(*) FROM public.cleansed_programs) <> _cleansed
     OR (SELECT count(*) FROM public.enriched_programs) <> _enriched
     OR (SELECT count(*) FROM public.courses) <> _courses THEN
    RAISE EXCEPTION 'scheduled_alias_stage_count_mismatch';
  END IF;
END;
$$;
