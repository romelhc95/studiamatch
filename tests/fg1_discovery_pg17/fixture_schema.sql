\set ON_ERROR_STOP on

CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN BYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fg1_readonly') THEN
    CREATE ROLE fg1_readonly NOLOGIN;
  END IF;
END
$$;
ALTER ROLE service_role BYPASSRLS;
GRANT anon, service_role, fg1_readonly TO postgres;

CREATE TABLE public.institutions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name varchar NOT NULL,
  slug varchar NOT NULL UNIQUE,
  website_url text,
  status varchar(50) DEFAULT 'Activa' CHECK (status IN ('Activa','Inactiva')),
  type varchar(50) CHECK (type IN ('Univ','Inst')),
  last_harvest_at timestamptz
);

CREATE TABLE public.institution_site_profiles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id uuid NOT NULL UNIQUE REFERENCES public.institutions(id) ON DELETE CASCADE,
  profile_status text NOT NULL DEFAULT 'active' CHECK (profile_status IN ('active', 'pending_review')),
  site_type text DEFAULT 'traditional_ssr' CHECK (site_type IN ('traditional_ssr','ecommerce','spa_js_heavy','paginated_catalog','catalog_link_extraction','cloudflare_protected')),
  discovery_mode text DEFAULT 'sitemap_bfs' CHECK (discovery_mode IN ('sitemap_bfs','hardcoded_urls','paginated_catalog','catalog_link_extraction')),
  seed_urls jsonb DEFAULT '[]'::jsonb,
  discovery_enabled boolean NOT NULL DEFAULT false,
  pipeline_enabled boolean NOT NULL DEFAULT false,
  production_enabled boolean NOT NULL DEFAULT false,
  circuit_open boolean NOT NULL DEFAULT false,
  circuit_opened_at timestamptz,
  diagnostic_status text NOT NULL DEFAULT 'not_requested' CHECK (diagnostic_status IN ('not_requested','verified','review_required','blocked')),
  diagnostic_observed jsonb NOT NULL DEFAULT '{}'::jsonb,
  diagnostic_suggested jsonb NOT NULL DEFAULT '{}'::jsonb,
  diagnostic_provenance jsonb NOT NULL DEFAULT '{}'::jsonb,
  allowed_resource_origins jsonb NOT NULL DEFAULT '[]'::jsonb,
  CONSTRAINT institution_site_profiles_active_requires_effective_mode
    CHECK (profile_status <> 'active' OR (site_type IS NOT NULL AND discovery_mode IS NOT NULL)),
  CONSTRAINT institution_site_profiles_pipeline_requires_discovery
    CHECK (NOT pipeline_enabled OR discovery_enabled),
  CONSTRAINT institution_site_profiles_production_requires_pipeline
    CHECK (NOT production_enabled OR pipeline_enabled),
  CONSTRAINT institution_site_profiles_resource_origins_array
    CHECK (jsonb_typeof(allowed_resource_origins) = 'array')
);

ALTER TABLE public.institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.institution_site_profiles ENABLE ROW LEVEL SECURITY;
CREATE POLICY institutions_service_role ON public.institutions
  FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY institutions_readonly_select ON public.institutions
  FOR SELECT TO fg1_readonly USING (true);
CREATE POLICY profiles_service_role ON public.institution_site_profiles
  FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY profiles_readonly_select ON public.institution_site_profiles
  FOR SELECT TO fg1_readonly USING (true);
GRANT USAGE ON SCHEMA public TO anon, service_role, fg1_readonly;
GRANT SELECT, INSERT ON public.institutions, public.institution_site_profiles TO service_role;
GRANT SELECT ON public.institutions, public.institution_site_profiles TO fg1_readonly;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;

CREATE FUNCTION public.fg1_deny_profile_for_test()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM public.institutions
    WHERE id = NEW.institution_id AND slug = 'universidad-denegada'
  ) THEN
    RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'fixture profile insert denied';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER fg1_fixture_profile_deny
  BEFORE INSERT ON public.institution_site_profiles
  FOR EACH ROW EXECUTE FUNCTION public.fg1_deny_profile_for_test();

CREATE TABLE public.fg1_fixture_event_sink (
  created_at timestamptz NOT NULL DEFAULT now(),
  event text NOT NULL
);
