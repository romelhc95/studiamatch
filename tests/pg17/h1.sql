-- Laboratory only, installed after fixture.sql and db/h2/editorial.sql.
BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::int/10000 <> 17 OR
    current_setting('listen_addresses') <> '' OR inet_server_addr() IS NOT NULL OR
    current_database() <> 'h1_disposable' THEN RAISE EXCEPTION 'wrong lab'; END IF;
END $$;
CREATE ROLE lab_h1 NOLOGIN;
CREATE ROLE lab_transition NOLOGIN;
CREATE SCHEMA h1;
REVOKE ALL ON SCHEMA h1 FROM PUBLIC;
GRANT USAGE ON SCHEMA h1 TO lab_h1;
-- The URL of the first 404/410 must survive unrelated probes and transient errors.
ALTER TABLE public.courses
  ADD COLUMN last_404_at timestamptz,
  ADD COLUMN last_404_url text,
  ADD CONSTRAINT incident_pair CHECK ((last_404_at IS NULL) = (last_404_url IS NULL));
GRANT SELECT, UPDATE(last_404_at,last_404_url,is_active) ON public.courses TO lab_transition;
GRANT SELECT, UPDATE(version) ON public.course_editorial_state TO lab_transition;
CREATE POLICY h1_lock_state ON public.course_editorial_state TO lab_transition USING (true) WITH CHECK(false);
CREATE POLICY h1_sources ON public.courses TO lab_transition USING (true) WITH CHECK(is_active IS FALSE OR is_active IS TRUE);
GRANT SELECT ON public.courses_public_effective TO lab_transition;
GRANT EXECUTE ON FUNCTION public.h2_ingest_page(jsonb) TO lab_h1;

-- The runner cannot enable a station, approve a profile or move the clock.
CREATE TABLE h1.control (
  singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
  pipeline_ready boolean NOT NULL DEFAULT false, paused boolean NOT NULL DEFAULT true,
  station text CHECK (station IN ('FG1','FG2','FG3')), tick timestamptz NOT NULL
);
INSERT INTO h1.control(tick) VALUES ('2030-01-01 00:00:00Z');
CREATE TABLE h1.profile (
  institution_id uuid PRIMARY KEY, origin text NOT NULL,
  profile_status text NOT NULL DEFAULT 'pending_review',
  discovery_enabled boolean NOT NULL DEFAULT false, pipeline_enabled boolean NOT NULL DEFAULT false,
  production_enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE h1.run (
  batch text PRIMARY KEY, station text NOT NULL, manifest text NOT NULL, started timestamptz NOT NULL
);
CREATE TABLE h1.attempt (
  batch text REFERENCES h1.run, item text NOT NULL, origin text NOT NULL,
  attempt int CHECK (attempt BETWEEN 1 AND 3), sent timestamptz NOT NULL,
  status int, resume_at timestamptz, PRIMARY KEY (batch,item,attempt)
);
CREATE TABLE h1.receipt (
  batch text REFERENCES h1.run, item text NOT NULL, outcome text NOT NULL,
  recorded timestamptz NOT NULL, PRIMARY KEY(batch,item)
);
CREATE TABLE h1.observation (
  course_id uuid PRIMARY KEY REFERENCES public.courses, batch text REFERENCES h1.run,
  observed timestamptz NOT NULL, status int NOT NULL, matched boolean NOT NULL,
  version int NOT NULL, location text NOT NULL, edition date
);
GRANT SELECT ON ALL TABLES IN SCHEMA h1 TO lab_h1;
GRANT INSERT(institution_id,origin) ON h1.profile TO lab_h1;
GRANT INSERT ON h1.run,h1.attempt,h1.receipt TO lab_h1;
GRANT UPDATE(status,resume_at) ON h1.attempt TO lab_h1;

-- FOR SHARE requires an UPDATE privilege. No row may be changed by the runner.
ALTER TABLE h1.control ENABLE ROW LEVEL SECURITY;
ALTER TABLE h1.profile ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_controls ON h1.control TO lab_h1 USING(true) WITH CHECK(false);
CREATE POLICY initial_profile ON h1.profile FOR INSERT TO lab_h1 WITH CHECK
 (profile_status='pending_review' AND NOT discovery_enabled AND NOT pipeline_enabled AND NOT production_enabled);
CREATE POLICY read_profiles ON h1.profile TO lab_h1 USING(true) WITH CHECK(false);
GRANT UPDATE(singleton) ON h1.control TO lab_h1;
GRANT UPDATE(profile_status) ON h1.profile TO lab_h1;

-- A 200 alone does not imply publication. This projection only narrows the
-- existing fixture. It is independent of the source's 72-hour grace.
CREATE VIEW h1.reviewable AS
 SELECT c.id FROM public.courses c
 JOIN public.course_editorial_state s ON s.course_id=c.id
 JOIN h1.observation o ON o.course_id=c.id
 JOIN h1.profile p USING(institution_id)
 WHERE p.profile_status='approved' AND p.pipeline_enabled AND NOT p.production_enabled AND c.is_active AND c.is_verified
   AND s.editorial_status <> 'archived' AND s.version=o.version
   AND o.status=200 AND o.matched AND c.url=o.location AND c.start_date=o.edition;
CREATE VIEW h1.visible AS
 SELECT v.id FROM public.courses_public_effective v JOIN h1.reviewable r USING(id)
 JOIN public.courses c USING(id) CROSS JOIN h1.control t
 WHERE v.start_date=c.start_date AND c.start_date >= (t.tick AT TIME ZONE 'UTC')::date;

-- Compare a fresh, locked identity to the one selected before the probe.
-- Reuse the historical lock order (no legacy membership in this fixture).
GRANT USAGE,CREATE ON SCHEMA h1 TO lab_transition;
CREATE FUNCTION h1.lock_ingest(cid uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 PERFORM pg_advisory_xact_lock(hashtextextended('h2-ingest:' || cid::text,0));
 PERFORM 1 FROM public.course_editorial_state WHERE course_id=cid FOR UPDATE;
 PERFORM 1 FROM public.courses WHERE id=cid FOR UPDATE;
END $$;
ALTER FUNCTION h1.lock_ingest(uuid) OWNER TO lab_transition;
REVOKE ALL ON FUNCTION h1.lock_ingest(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION h1.lock_ingest(uuid) TO lab_h1;
GRANT SELECT ON h1.control,h1.profile,h1.observation,h1.run TO lab_transition;
GRANT UPDATE(singleton) ON h1.control TO lab_transition;
GRANT UPDATE(profile_status) ON h1.profile TO lab_transition;
CREATE POLICY profile_lock ON h1.profile TO lab_transition USING(true) WITH CHECK(false);
CREATE POLICY control_read ON h1.control TO lab_transition USING(true) WITH CHECK(false);
GRANT INSERT, UPDATE ON h1.observation TO lab_transition;
CREATE FUNCTION h1.transition(cid uuid, institution uuid, location text, snapshot jsonb,
                              round_id text, code int, same_card boolean, observed_at timestamptz,
                              hold_removals boolean)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog,pg_temp AS $$
DECLARE
 c public.courses;
 s public.course_editorial_state;
 previous h1.observation;
 public_now boolean;
BEGIN
 PERFORM 1 FROM h1.control t JOIN h1.run r ON r.station=t.station
   WHERE t.pipeline_ready AND NOT t.paused AND t.station='FG3' AND r.batch=round_id
     AND observed_at BETWEEN r.started AND t.tick FOR SHARE OF t;
 IF NOT FOUND THEN RETURN 'stale'; END IF;
 PERFORM 1 FROM h1.profile p WHERE p.institution_id=institution AND p.pipeline_enabled
   AND p.profile_status='approved' AND NOT p.production_enabled FOR SHARE;
 IF NOT FOUND THEN RETURN 'stale'; END IF;
 SELECT * INTO s FROM public.course_editorial_state WHERE course_id=cid FOR UPDATE;
 SELECT * INTO c FROM public.courses WHERE id=cid FOR UPDATE;
 SELECT EXISTS (SELECT FROM public.courses_public_effective v WHERE v.id=cid) INTO public_now;
 IF c.id IS NULL OR s.course_id IS NULL OR c.institution_id IS DISTINCT FROM institution
    OR c.url IS DISTINCT FROM location OR s.editorial_status='archived'
    OR snapshot IS DISTINCT FROM (SELECT stamp FROM h1.source WHERE id=cid)
    OR observed_at IS NULL OR observed_at > (SELECT tick FROM h1.control)
    OR code IS NULL OR code NOT BETWEEN 0 AND 599 OR same_card IS NULL
    OR hold_removals IS NULL THEN RETURN 'stale'; END IF;
 SELECT * INTO previous FROM h1.observation WHERE course_id=cid;
 IF previous.batch=round_id OR previous.observed >= observed_at THEN RETURN 'stale'; END IF;
 IF NOT c.is_active THEN RETURN 'inactive'; END IF;
 INSERT INTO h1.observation VALUES(cid,round_id,observed_at,code,same_card,s.version,location,c.start_date)
 ON CONFLICT(course_id) DO UPDATE SET batch=excluded.batch, observed=excluded.observed,
   status=excluded.status, matched=excluded.matched, version=excluded.version,
   location=excluded.location, edition=excluded.edition;
 IF NOT public_now OR NOT c.is_verified THEN RETURN 'review_only'; END IF;
 IF code=200 AND same_card THEN
   IF c.last_404_at IS NULL THEN RETURN 'verified'; END IF;
   UPDATE public.courses SET last_404_at=NULL,last_404_url=NULL WHERE id=cid;
   RETURN 'recovered';
 END IF;
 IF code NOT IN (404,410) THEN RETURN 'inconclusive'; END IF;
 IF c.last_404_at IS NULL OR c.last_404_url IS DISTINCT FROM c.url THEN
   UPDATE public.courses SET last_404_at=observed_at,last_404_url=c.url WHERE id=cid;
   RETURN 'grace_started';
 END IF;
 IF observed_at <= c.last_404_at + interval '72 hours' THEN RETURN 'grace_pending'; END IF;
 IF hold_removals THEN RETURN 'held'; END IF;
 UPDATE public.courses SET is_active=false WHERE id=cid;
 RETURN 'withdrawn';
END $$;
REVOKE ALL ON FUNCTION h1.transition(uuid,uuid,text,jsonb,text,int,boolean,timestamptz,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION h1.transition(uuid,uuid,text,jsonb,text,int,boolean,timestamptz,boolean) TO lab_h1;
CREATE VIEW h1.source AS
 SELECT c.id,c.institution_id,c.url,c.start_date,c.is_active,s.editorial_status,
   jsonb_build_array(c.xmin::text,s.xmin::text,s.version,c.url,c.last_404_at,c.last_404_url,c.is_active,
                     c.is_verified,c.start_date,s.editorial_status) AS stamp
 FROM public.courses c JOIN public.course_editorial_state s ON s.course_id=c.id;
GRANT SELECT ON h1.source TO lab_h1,lab_transition;
ALTER FUNCTION h1.transition(uuid,uuid,text,jsonb,text,int,boolean,timestamptz,boolean) OWNER TO lab_transition;
REVOKE CREATE ON SCHEMA h1 FROM lab_transition;
COMMIT;
