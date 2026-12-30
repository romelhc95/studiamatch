-- Orden de un uso. El custodio autentica por separado al operador y al aprobador.
DECLARE
  raw text:=current_setting('sm.pair_order',true);
  q jsonb:=raw::jsonb;
  turn_on boolean:=q->>'action'='enable';
  who uuid:=(q->>'institution')::uuid;
  prev uuid:=(q->>'previous')::uuid;
  stamp timestamptz:=clock_timestamp();
  until_at timestamptz:=to_timestamp((q->>'until')::bigint);
  target text:=encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),
    current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex');
BEGIN
  IF (raw IS JSON OBJECT WITH UNIQUE KEYS AND jsonb_typeof(q)='object'
      AND q-ARRAY['id','action','target','operator','approver','institution','pair','origin','since','until','previous','site_type','extra_seed','extractor','auto_until']='{}'::jsonb
      AND NOT EXISTS(SELECT FROM jsonb_each(q) e WHERE jsonb_typeof(e.value)<>'string')
      AND q->>'site_type' IN ('ecommerce','spa_js_heavy','traditional_ssr')
      AND (NOT q?'extractor' OR (turn_on AND q->>'extractor' ~ '^[0-9a-f]{64}$'))
      AND (NOT q?'auto_until' OR (q?'extractor' AND q->>'auto_until' ~ '^[0-9]{10}$'
        AND to_timestamp((q->>'auto_until')::bigint) BETWEEN until_at AND stamp+interval '7 days'))
      AND q->>'action' IN ('enable','disable') AND turn_on=NOT (q ? 'previous')
      AND q->>'id'=((q->>'id')::uuid)::text AND q->>'institution'=who::text
      AND q->>'target'=target AND target=current_setting('sm.expected_target',true)
      AND q->>'operator'=current_setting('sm.operator',true)
      AND q->>'approver'=current_setting('sm.approver',true)
      AND q->>'operator'<>q->>'approver'
      AND q->>'operator' ~ '^[a-f0-9]{64}$' AND q->>'approver' ~ '^[a-f0-9]{64}$'
      AND q->>'pair' ~ '^[a-f0-9]{64}$' AND q->>'origin' ~ '^https://[a-z0-9.-]+$'
      AND encode(sha256(convert_to(raw,'UTF8')),'hex')=current_setting('sm.approval',true)
      AND q->>'since' ~ '^[0-9]{10}$' AND q->>'until' ~ '^[0-9]{10}$'
      AND (q->>'until')::bigint-(q->>'since')::bigint BETWEEN 1 AND 300
      AND to_timestamp((q->>'since')::bigint)<=stamp AND stamp<until_at) IS NOT TRUE
  THEN RAISE EXCEPTION 'Orden no acreditada'; END IF;
  IF NOT EXISTS(SELECT FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
      ON p.institution_id=i.id WHERE i.id=who AND p.site_type=q->>'site_type' AND i.is_active<>turn_on AND p.is_active<>turn_on
        AND (i.website_url=q->>'origin' OR starts_with(i.website_url,(q->>'origin')||'/'))
        AND (NOT (q ? 'extra_seed') OR (turn_on AND p.site_type='traditional_ssr'
          AND q->>'origin'='https://posgrado.utec.edu.pe'
          AND q->>'extra_seed'='https://posgrado.utec.edu.pe/cursos/programa-en-python'
          AND NOT (p.seed_urls ? (q->>'extra_seed'))))
        AND (NOT turn_on OR CASE q->>'origin'
          WHEN 'https://posgrado.utec.edu.pe' THEN p.site_type='traditional_ssr' AND
            (q ? 'extra_seed' OR p.seed_urls ? 'https://posgrado.utec.edu.pe/cursos/programa-en-python')
          WHEN 'https://www.datapath.ai' THEN p.site_type='spa_js_heavy' AND
            p.seed_urls ? 'https://www.datapath.ai/rutas/bootcamp-data-engineer'
          WHEN 'https://www.educacionit.com' THEN p.site_type='spa_js_heavy' AND
            p.seed_urls ? 'https://www.educacionit.com/curso-de-python-con-ia'
          ELSE true END)
        AND (NOT turn_on OR p.max_courses_per_run>0)
        AND jsonb_array_length(p.seed_urls)>0 AND NOT EXISTS(SELECT FROM jsonb_array_elements_text(p.seed_urls) s(url)
             WHERE (s.url=q->>'origin' OR starts_with(s.url,(q->>'origin')||'/')) IS NOT TRUE)
        AND sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))=decode(q->>'pair','hex'))
     OR (turn_on AND EXISTS(SELECT FROM catalogo_privado.pair_event
        WHERE site_type=q->>'site_type' OR origin=q->>'origin'))
     OR (NOT turn_on AND NOT EXISTS(SELECT FROM catalogo_privado.pair_event WHERE order_id=prev AND active AND site_type=q->>'site_type'
           AND institution_id=who AND origin=q->>'origin' AND pair_hash=decode(q->>'pair','hex')))
  THEN RAISE EXCEPTION 'Par, origen o estado incompatible'; END IF;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  SET LOCAL search_path=pg_catalog,catalogo_privado,pg_temp;
  PERFORM set_config('sm.pair_id',who::text,true);
  CREATE POLICY own_read ON pair_event FOR SELECT TO sm_catalog_owner USING(institution_id=current_setting('sm.pair_id')::uuid);
  CREATE POLICY own_event ON pair_event FOR INSERT TO sm_catalog_owner WITH CHECK(institution_id=current_setting('sm.pair_id')::uuid);
  CREATE POLICY own_read ON institutions FOR SELECT TO sm_catalog_owner USING(id=current_setting('sm.pair_id')::uuid);
  CREATE POLICY own_read ON institution_profiles FOR SELECT TO sm_catalog_owner USING(institution_id=current_setting('sm.pair_id')::uuid);
  CREATE POLICY own_change ON institutions FOR UPDATE TO sm_catalog_owner USING(id=current_setting('sm.pair_id')::uuid);
  CREATE POLICY own_change ON institution_profiles FOR UPDATE TO sm_catalog_owner USING(institution_id=current_setting('sm.pair_id')::uuid);
  INSERT INTO pair_event(order_id,institution_id,active,origin,pair_hash,operator_hash,approver_hash,approval_hash,previous_id,site_type,extra_seed,extractor,auto_until)
    VALUES ((q->>'id')::uuid,who,turn_on,q->>'origin',decode(q->>'pair','hex'),decode(q->>'operator','hex'),
      decode(q->>'approver','hex'),sha256(convert_to(raw,'UTF8')),prev,q->>'site_type',q->>'extra_seed',
      decode(q->>'extractor','hex'),to_timestamp((q->>'auto_until')::bigint));
  UPDATE institutions SET is_active=turn_on WHERE id=who AND is_active<>turn_on;
  IF NOT FOUND THEN RAISE EXCEPTION 'Institución ausente'; END IF;
  UPDATE institution_profiles SET is_active=turn_on WHERE institution_id=who AND is_active<>turn_on;
  IF NOT FOUND THEN RAISE EXCEPTION 'Perfil ausente'; END IF;
  IF NOT turn_on THEN
    -- Libera solo el lote de este par, aunque la estación siga abierta para otro tipo.
    UPDATE flow_batch SET phase='failed' WHERE institution_id=who AND phase='running';
  END IF;
  DROP POLICY own_change ON institution_profiles;
  DROP POLICY own_change ON institutions;
  DROP POLICY own_read ON institution_profiles;
  DROP POLICY own_read ON institutions;
  DROP POLICY own_event ON pair_event;
  DROP POLICY own_read ON pair_event;
  SET LOCAL ROLE NONE;
  SET LOCAL search_path=pg_catalog;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF NOT EXISTS(SELECT FROM catalogo_privado.institutions i JOIN catalogo_privado.institution_profiles p
    ON i.id=p.institution_id JOIN catalogo_privado.pair_event e ON e.institution_id=i.id
    WHERE e.order_id=(q->>'id')::uuid AND e.active=turn_on AND i.is_active=turn_on AND p.is_active=turn_on)
    OR clock_timestamp()>=until_at THEN RAISE EXCEPTION 'Sin confirmación'; END IF;
END;
