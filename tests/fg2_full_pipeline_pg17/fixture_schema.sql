\set ON_ERROR_STOP on

ALTER TABLE public.institutions
  ADD COLUMN IF NOT EXISTS last_harvest_at timestamptz,
  ADD COLUMN IF NOT EXISTS last_harvest_duration_sec integer;

-- Current Pro snapshot columns missing from the earlier PG17 baseline.
ALTER TABLE public.enriched_programs
  ADD COLUMN IF NOT EXISTS brochure_url text;
ALTER TABLE public.course_editorial_state
  ADD COLUMN IF NOT EXISTS published_manual_overrides jsonb,
  ADD COLUMN IF NOT EXISTS published_manual_start_date date,
  ADD COLUMN IF NOT EXISTS published_editorial_values jsonb,
  ADD COLUMN IF NOT EXISTS availability_override_status text,
  ADD COLUMN IF NOT EXISTS availability_evidence_url text,
  ADD COLUMN IF NOT EXISTS availability_observed_at timestamptz,
  ADD COLUMN IF NOT EXISTS availability_valid_until timestamptz,
  ADD COLUMN IF NOT EXISTS availability_override_by uuid;

ALTER TABLE public.courses
  ALTER COLUMN category TYPE varchar USING category::varchar;

ALTER TABLE public.institution_site_profiles
  ADD COLUMN IF NOT EXISTS id uuid DEFAULT gen_random_uuid(),
  ADD COLUMN IF NOT EXISTS section_course_type_map jsonb DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS duration_regex text,
  ADD COLUMN IF NOT EXISTS allowed_resource_origins jsonb NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS auto_generated boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS max_courses_per_run integer DEFAULT 500,
  ADD COLUMN IF NOT EXISTS profile_status text NOT NULL DEFAULT 'active',
  ADD COLUMN IF NOT EXISTS soft_delete_before_scrape boolean DEFAULT false,
  ADD COLUMN IF NOT EXISTS created_at timestamptz DEFAULT now(),
  ADD COLUMN IF NOT EXISTS updated_at timestamptz DEFAULT now(),
  ADD COLUMN IF NOT EXISTS diagnostic_status text NOT NULL DEFAULT 'not_requested',
  ADD COLUMN IF NOT EXISTS diagnostic_observed jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS diagnostic_suggested jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS diagnostic_provenance jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE public.institution_site_profiles
  ALTER COLUMN id SET NOT NULL,
  ALTER COLUMN created_at DROP NOT NULL,
  ALTER COLUMN updated_at DROP NOT NULL,
  ALTER COLUMN allowed_url_patterns DROP NOT NULL,
  ALTER COLUMN catalog_max_pages DROP NOT NULL,
  ALTER COLUMN catalog_scroll_iterations DROP NOT NULL,
  ALTER COLUMN catalog_url_patterns DROP NOT NULL,
  ALTER COLUMN detail_wait_ms DROP NOT NULL,
  ALTER COLUMN exclusion_patterns DROP NOT NULL,
  ALTER COLUMN field_defaults DROP NOT NULL,
  ALTER COLUMN noise_patterns DROP NOT NULL,
  ALTER COLUMN pipeline_ready DROP NOT NULL,
  ALTER COLUMN popup_close_selectors DROP NOT NULL,
  ALTER COLUMN requires_cloudflare_bypass DROP NOT NULL,
  ALTER COLUMN requires_stealth DROP NOT NULL,
  ALTER COLUMN section_keywords DROP NOT NULL,
  ALTER COLUMN section_mode_map DROP NOT NULL,
  ALTER COLUMN seed_urls DROP NOT NULL,
  ALTER COLUMN title_prefix_removals DROP NOT NULL,
  ALTER COLUMN title_split_separators DROP NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS fg2_fixture_site_profile_id_unique
  ON public.institution_site_profiles (id);

-- Constraint names are not globally unique in PostgreSQL. This fixture
-- catches migrations that mistake a same-named check on another relation
-- for the FG2 profile constraint.
CREATE TABLE public.fg2_constraint_name_collision_fixture (
  enabled boolean NOT NULL,
  CONSTRAINT institution_site_profiles_active_requires_effective_mode
    CHECK (enabled)
);

CREATE OR REPLACE FUNCTION public.fg2_fixture_touch_updated_at()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS fg2_fixture_site_profile_updated_at
  ON public.institution_site_profiles;
CREATE TRIGGER fg2_fixture_site_profile_updated_at
  BEFORE UPDATE ON public.institution_site_profiles
  FOR EACH ROW EXECUTE FUNCTION public.fg2_fixture_touch_updated_at();

-- PostgREST v13 supplies the verified JWT as request.jwt.claims. Mirror the
-- Supabase auth.uid compatibility behavior while retaining the older GUC
-- fallback used by the shared PG17 test bootstrap.
CREATE OR REPLACE FUNCTION auth.uid()
RETURNS uuid LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  SELECT COALESCE(
    NULLIF(current_setting('request.jwt.claim.sub', true), ''),
    NULLIF(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'
  )::uuid
$$;
