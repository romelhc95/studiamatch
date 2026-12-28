-- Ensayo cerrado. Cargar únicamente estas columnas en la misma transacción.
BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL DateStyle='ISO, YMD';
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='10s';
DO $gate$
BEGIN
  IF current_database()<>'catalog_lab' OR current_setting('listen_addresses')<>'' OR
     current_user<>'postgres' OR session_user<>current_user OR current_setting('role')<>'none'
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole)
  THEN RAISE EXCEPTION 'Solo laboratorio privado'; END IF;
END
$gate$;
CREATE TEMP TABLE sm_institutions (
  id uuid PRIMARY KEY, name text NOT NULL, slug varchar NOT NULL, is_mock_data boolean NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE sm_categories (
  id uuid PRIMARY KEY, name text NOT NULL, is_mock_data boolean NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE sm_courses (
  id uuid PRIMARY KEY, institution_id uuid NOT NULL, category_id uuid, name text NOT NULL, slug varchar NOT NULL,
  url text, price_pen numeric, price_status text, mode text, duration text, description_long text,
  syllabus text, target_audience text, requirements text, certification text, benefits text, objectives text,
  start_date date CHECK (isfinite(start_date)), start_date_text text, course_type text, brochure_url text,
  expected_monthly_salary numeric, seniority_level varchar, roi_months numeric, view_count integer,
  comparison_count integer, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL,
  is_mock_data boolean NOT NULL, is_active boolean NOT NULL, editorial_status text NOT NULL, withdrawn_at timestamptz,
  CHECK (is_mock_data OR (url IS NOT NULL AND btrim(url)<>'')),
  CHECK (isfinite(created_at) AND isfinite(updated_at) AND updated_at>=created_at)
) ON COMMIT DROP;
CREATE UNIQUE INDEX ON sm_courses(url) WHERE NOT is_mock_data;
CREATE TEMP TABLE sm_editions (
  edition_id uuid PRIMARY KEY, course_id uuid NOT NULL, start_date date NOT NULL, is_active boolean NOT NULL,
  editorial_status text NOT NULL, withdrawn_at timestamptz, revision bigint NOT NULL, is_mock_data boolean NOT NULL
) ON COMMIT DROP;
-- El operador fija el resumen del corte completo antes de cargar, incluidos los descartes.
CREATE TEMP TABLE sm_cut (sha256 text PRIMARY KEY CHECK (sha256 ~ '^[a-f0-9]{64}$')) ON COMMIT DROP;
