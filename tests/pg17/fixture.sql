-- Synthetic predecessor for the additive functions. No external Auth, HTTP or provider data.
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN;
CREATE SCHEMA private;
CREATE SCHEMA auth;
CREATE TABLE public.courses (
  id uuid PRIMARY KEY, institution_id uuid NOT NULL, category_id uuid,
  slug text NOT NULL UNIQUE, url text UNIQUE, name text NOT NULL, mode varchar, duration varchar,
  start_date date, is_verified boolean NOT NULL, is_active boolean NOT NULL DEFAULT true,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE public.course_editorial_state (
  course_id uuid PRIMARY KEY REFERENCES public.courses(id),
  editorial_status text NOT NULL DEFAULT 'pending_review' CHECK (editorial_status IN ('pending_review','draft','published','archived')),
  quality_status text NOT NULL CHECK (quality_status IN ('pending','complete','blocked')),
  missing_fields text[] NOT NULL, field_sources jsonb NOT NULL, field_timestamps jsonb NOT NULL,
  manual_overrides jsonb NOT NULL DEFAULT '{}', manual_start_date date, manual_updated_at timestamptz,
  manual_updated_by uuid, published_editorial_values jsonb,
  editorial_metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(editorial_metadata) = 'object'),
  is_sponsored boolean NOT NULL DEFAULT false,
  sponsored_priority integer NOT NULL DEFAULT 0 CHECK (sponsored_priority >= 0),
  lead_cta_enabled boolean NOT NULL DEFAULT false, updated_at timestamptz NOT NULL DEFAULT now(),
  version integer NOT NULL DEFAULT 1 CHECK (version > 0)
);
CREATE TABLE public.course_editorial_audit (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), course_id uuid NOT NULL REFERENCES public.courses(id),
  actor_user_id uuid, action text NOT NULL, old_values jsonb, new_values jsonb, reason text,
  request_id text UNIQUE, request_payload_hash text
);
CREATE TABLE public.leads(id uuid PRIMARY KEY);
CREATE TABLE public.admin_members (
  user_id uuid PRIMARY KEY, role text NOT NULL, is_active boolean NOT NULL, account_status text NOT NULL
);
INSERT INTO public.admin_members VALUES
 ('10000000-0000-4000-8000-000000000001','admin',true,'ready'),
 ('10000000-0000-4000-8000-000000000002','user',true,'ready'),
 ('10000000-0000-4000-8000-000000000003','admin',false,'ready'),
 ('10000000-0000-4000-8000-000000000004','admin',true,'invited');
ALTER TABLE public.admin_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.courses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.course_editorial_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.course_editorial_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.leads ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.courses,public.course_editorial_state,public.course_editorial_audit,public.leads
 FROM PUBLIC,anon,authenticated,service_role;
GRANT SELECT ON public.course_editorial_state,public.course_editorial_audit TO service_role;
CREATE POLICY service_state_read ON public.course_editorial_state FOR SELECT TO service_role USING (true);
CREATE POLICY service_audit_read ON public.course_editorial_audit FOR SELECT TO service_role USING (true);

CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid
$$;
CREATE FUNCTION auth.jwt() RETURNS jsonb LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('request.jwt.claims',true),'')::jsonb
$$;
-- Free's helper can return SQL NULL when both sources lack an AAL claim.
CREATE FUNCTION public.admin_has_aal2() RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
  claim_aal TEXT;
BEGIN
  claim_aal := COALESCE((SELECT auth.jwt() ->> 'aal'), current_setting('request.jwt.claim.aal', true));
  RETURN claim_aal = 'aal2';
EXCEPTION WHEN OTHERS THEN
  RETURN false;
END;
$$;
CREATE FUNCTION public.admin_require_aal2() RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF NOT public.admin_has_aal2() THEN
    RAISE EXCEPTION 'MFA aal2 required';
  END IF;
END;
$$;
CREATE FUNCTION public.admin_is_active_admin() RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE current_user_id UUID := (SELECT auth.uid());
BEGIN
  RETURN current_user_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.admin_members AS member
    WHERE member.user_id = current_user_id AND member.role = 'admin'
      AND member.is_active = true AND member.account_status = 'ready'
  );
END;
$$;
REVOKE ALL ON FUNCTION public.admin_has_aal2(), public.admin_require_aal2(), public.admin_is_active_admin()
  FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_has_aal2(), public.admin_require_aal2(), public.admin_is_active_admin()
  TO authenticated, service_role;
CREATE FUNCTION private.prevent_audit_changes() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'append-only';
END;
$$;
CREATE TRIGGER audit_immutable BEFORE UPDATE OR DELETE ON public.course_editorial_audit
 FOR EACH ROW EXECUTE FUNCTION private.prevent_audit_changes();

-- Quality contract for the fixture. The candidate calls this boundary as in the previous schema.
CREATE FUNCTION private.h2_required_missing_fields(c public.courses, manual jsonb)
RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT ARRAY(SELECT field FROM (VALUES
    ('name',coalesce(manual->>'name',c.name)), ('institution',c.institution_id::text),
    ('url',c.url), ('slug',c.slug), ('category',c.category_id::text),
    ('mode',coalesce(manual->>'mode',c.mode)), ('duration',coalesce(manual->>'duration',c.duration))
  ) AS required(field,value)
  WHERE value IS NULL OR lower(btrim(value)) IN ('','none','null','nan','consultar','a consultar','sin confirmar')
  ORDER BY array_position(ARRAY['name','institution','url','slug','category','mode','duration'],field))
$$;

CREATE FUNCTION public.h2_update_course_quality(cid uuid, missing text[], origins jsonb, stamps jsonb,
                                                token text, fingerprint text)
RETURNS public.course_editorial_state LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
  result public.course_editorial_state;
  previous public.course_editorial_state;
BEGIN
  SELECT * INTO previous FROM public.course_editorial_state WHERE course_id=cid FOR UPDATE;
  IF missing IS DISTINCT FROM (SELECT private.h2_required_missing_fields(c,coalesce(previous.manual_overrides,'{}'))
                               FROM public.courses c WHERE c.id=cid) THEN
    RAISE EXCEPTION 'missing fields mismatch';
  END IF;
  INSERT INTO public.course_editorial_state(course_id,quality_status,missing_fields,field_sources,field_timestamps)
  VALUES(cid,CASE WHEN cardinality(missing)=0 THEN 'complete' ELSE 'pending' END,missing,origins,stamps)
  ON CONFLICT(course_id) DO UPDATE SET quality_status=EXCLUDED.quality_status,
    missing_fields=EXCLUDED.missing_fields,field_sources=EXCLUDED.field_sources,
    field_timestamps=EXCLUDED.field_timestamps,updated_at=now(),version=public.course_editorial_state.version+1
  RETURNING * INTO result;
  INSERT INTO public.course_editorial_audit(course_id,action,old_values,new_values,request_id,request_payload_hash)
  VALUES(cid,'quality_recomputed',to_jsonb(previous),to_jsonb(result),token,fingerprint);
  RETURN result;
END;
$$;
REVOKE ALL ON FUNCTION public.h2_update_course_quality(uuid,text[],jsonb,jsonb,text,text)
 FROM PUBLIC,anon,authenticated,service_role;
GRANT EXECUTE ON FUNCTION public.h2_update_course_quality(uuid,text[],jsonb,jsonb,text,text) TO service_role;

-- Minimal publication fixture, deliberately independent of the candidate.
CREATE FUNCTION public.fixture_transition(cid uuid, requested text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
  before_state public.course_editorial_state;
  after_state public.course_editorial_state;
BEGIN
  PERFORM public.admin_require_aal2();
  IF NOT public.admin_is_active_admin() THEN RAISE EXCEPTION 'admin required' USING ERRCODE='42501'; END IF;
  SELECT * INTO STRICT before_state FROM public.course_editorial_state WHERE course_id=cid FOR UPDATE;
  IF requested='published' AND before_state.quality_status='complete'
      AND EXISTS (SELECT FROM public.courses WHERE id=cid AND is_verified AND is_active) THEN
    UPDATE public.course_editorial_state s SET editorial_status='published',version=s.version+1,
      published_editorial_values=jsonb_build_object('name',coalesce(s.manual_overrides->>'name',c.name),
          'start_date',coalesce(s.manual_start_date,c.start_date),'mode',c.mode,'duration',c.duration)
      FROM public.courses c WHERE s.course_id=cid AND c.id=cid RETURNING s.* INTO after_state;
  ELSIF requested='pending_review' AND before_state.editorial_status='published' THEN
    UPDATE public.course_editorial_state SET editorial_status='pending_review',version=version+1
      WHERE course_id=cid RETURNING * INTO after_state;
  ELSE
    RAISE EXCEPTION 'invalid transition';
  END IF;
  INSERT INTO public.course_editorial_audit(course_id,action,actor_user_id,old_values,new_values)
  VALUES(cid,requested,auth.uid(),to_jsonb(before_state),to_jsonb(after_state));
END;
$$;
REVOKE ALL ON FUNCTION public.fixture_transition(uuid,text) FROM PUBLIC,anon,service_role;
GRANT EXECUTE ON FUNCTION public.fixture_transition(uuid,text) TO authenticated;
CREATE VIEW public.courses_public_effective AS
 SELECT c.id, s.published_editorial_values->>'name' AS name,
        (s.published_editorial_values->>'start_date')::date AS start_date,
        s.published_editorial_values->>'mode' AS mode, s.published_editorial_values->>'duration' AS duration,
        c.updated_at
 FROM public.courses c JOIN public.course_editorial_state s ON s.course_id=c.id
 WHERE s.editorial_status='published' AND c.is_active AND c.is_verified;
GRANT SELECT ON public.courses_public_effective TO anon,authenticated;
