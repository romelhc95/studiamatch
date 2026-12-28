// Solo composición en memoria. No hay transporte, ejecución, escritura de archivos ni registro.
import { createHash } from 'node:crypto';
const fail = () => { throw new Error('Corte institucional incompatible'); };
const institution = 'id name slug website_url official_website type region'.split(' ');
const numbers = 'catalog_max_pages catalog_scroll_iterations detail_wait_ms max_courses_per_run max_consecutive_errors'.split(' ');
const texts = 'catalog_link_selector price_regex duration_regex'.split(' ');
const arrays = 'catalog_url_patterns popup_close_selectors title_prefix_removals title_split_separators allowed_url_patterns noise_patterns url_type_rules'.split(' ');
const objects = 'section_keywords field_defaults section_mode_map section_course_type_map field_selectors label_selectors extraction_transforms extraction_confidence'.split(' ');
const profile = ['institution_id','site_type','discovery_mode','seed_urls','exclusion_patterns',...numbers,...texts,...arrays,...objects];
const object = value => value!==null && typeof value==='object' && !Array.isArray(value);
const nonempty = value => typeof value==='string' && value.trim()!=='';
function shape(value,keys) {
  if (!object(value) || Object.keys(value).length!==keys.length || !keys.every(k=>Object.hasOwn(value,k))) fail();
}

// Rechazos defensivos de campos anidados. El productor debe revisar también el contenido libre.
// Nunca se interpretan expresiones, selectores o transformaciones.
const descriptionKeys = new Map([
  ['extraction_confidence','description'], ['field_selectors','description'], ['label_selectors','description_label'],
]);
function inert(value, field) {
  if (typeof value==='string' && (/(?:javascript|vbscript|data):|<script\b|\b(?:eval|function)\s*\(|=>/i.test(value) ||
      /[^\s@]+@[^\s@]+\.[a-z]+/i.test(value))) fail();
  if (value && typeof value==='object') for (const [key,item] of Object.entries(value)) {
    // Solo esas tres propiedades directas son rótulos acreditados. Sus valores
    // siguen pasando por la validación recursiva, sin excepción.
    if (descriptionKeys.get(field)===key && typeof item!=='string') fail();
    const normalized=key.toLowerCase().replace(/[^a-z0-9]/g,'');
    if (/(?:contact|email|phone|note|cookie|secret|password|credential|token|proxy|captcha|stealth|evasion|bypass|headless|useragent|webhook|header|enabled|isactive|staging|flags)/.test(normalized) ||
        /^(?:status|active|code|js|sql|eval|exec|command|user|userid|auth|authorization|prototype|constructor|proto|.*script|script.*)$/.test(normalized)) fail();
    inert(item);
  }
}

function validate(data) {
  shape(data,['institutions','profiles']);
  if (![data.institutions,data.profiles].every(a=>Array.isArray(a) && a.length===28)) fail();
  let prev='', seeded=0;
  for (const [index,i] of data.institutions.entries()) {
    const p=data.profiles[index];
    shape(i,institution);
    shape(p,profile);
    if (!nonempty(i.id) || !/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(i.id) ||
        i.id<=prev || p.institution_id!==i.id || i.slug==='h3req1-test-fixture-20261026' ||
        ![i.name,i.slug,i.website_url,i.type,p.site_type,p.discovery_mode].every(nonempty) ||
        i.official_website!==null || (i.region!==null && typeof i.region!=='string')) fail();
    prev=i.id;
    if (!numbers.every(k=>Number.isInteger(p[k]) && p[k]>=-2147483648 && p[k]<=2147483647) ||
        !texts.every(k=>p[k]===null || typeof p[k]==='string') ||
        !arrays.every(k=>p[k]===null || Array.isArray(p[k])) ||
        !objects.every(k=>p[k]===null || object(p[k])) ||
        !(p.exclusion_patterns===null || Array.isArray(p.exclusion_patterns) || object(p.exclusion_patterns)) ||
        !Array.isArray(p.seed_urls)) fail();
    if (p.seed_urls.length) seeded++;
    for (const url of [i.website_url,...p.seed_urls]) {
      if (!nonempty(url) || !/^https?:\/\//i.test(url)) fail();
      const u=new URL(url);
      if (u.username || u.password || [...u.searchParams.keys()].some(k=>/token|secret|password|api[_-]?key/i.test(k))) fail();
    }
    for (const item of Object.values(i)) inert(item);
    for (const [field,item] of Object.entries(p)) inert(item,field);
  }
  if (seeded!==19) fail();
}

function checkPin(pin) {
  if (typeof pin!=='string' || !/^[a-f0-9]{64}$/.test(pin)) fail();
}

// Misma lectura en la transacción y en la conciliación posterior. Solo entrega agregados.
export function receiptSQL(pin) {
  checkPin(pin);
  return `
WITH i AS (
  SELECT count(*) n, bool_and(NOT is_active AND official_website IS NULL
    AND slug<>'h3req1-test-fixture-20261026') closed, jsonb_agg(to_jsonb(x)-'is_active' ORDER BY id) rows
  FROM catalogo_privado.institutions x
), p AS (
  SELECT count(*) n, bool_and(NOT is_active) closed,
    count(*) FILTER (WHERE jsonb_array_length(seed_urls)>0) seeded,
    jsonb_agg(to_jsonb(x)-'is_active' ORDER BY institution_id) rows
  FROM catalogo_privado.institution_profiles x
), measured AS (
  SELECT i.n institutions, p.n profiles, p.seeded, i.closed AND p.closed closed,
    (SELECT count(*) FROM catalogo_privado.institutions a JOIN catalogo_privado.institution_profiles b ON b.institution_id=a.id) pairs,
    (SELECT count(*) FROM catalogo_privado.courses) courses,
    (SELECT count(*) FROM catalogo_privado.categories) categories,
    encode(sha256(convert_to(jsonb_build_object('institutions',i.rows,'profiles',p.rows)::text,'UTF8')),'hex') digest
  FROM i,p
)
SELECT jsonb_build_object('institutions',institutions,'profiles',profiles,'seeded',seeded,
  'unseeded',profiles-seeded,'pairs',pairs,'courses',courses,'categories',categories,'sha256',digest,
  'verified',coalesce(digest='${pin}' AND institutions=28 AND profiles=28 AND pairs=28 AND seeded=19
    AND closed AND courses=0 AND categories=0 AND NOT EXISTS (SELECT FROM public.courses_public_effective)
    AND NOT EXISTS (SELECT FROM public.institutions) AND NOT EXISTS (SELECT FROM public.categories)
    AND (SELECT version FROM public.studiamatch_version_certificacion)='20261228031406',false))
FROM measured`;
}

export function privateSQL(raw,pin) {
  checkPin(pin);
  if (typeof raw!=='string' || createHash('sha256').update(raw).digest('hex')!==pin) fail();
  try { validate(JSON.parse(raw)); } catch { fail(); }
  // Conservar decimales exactos y evitar interpolar texto de origen en SQL.
  return `DO $carga$
DECLARE
  raw text := convert_from(decode('${Buffer.from(raw).toString('base64')}','base64'),'UTF8');
  payload jsonb;
  owner_id oid := 'sm_catalog_owner'::regrole;
  prior pg_auth_members[];
  result jsonb;
BEGIN
  SET LOCAL search_path=pg_catalog;
  SET LOCAL lock_timeout='2s';
  IF current_user<>'postgres' OR session_user<>current_user OR current_setting('role')<>'none'
     OR current_setting('server_version_num')::int/10000<>17
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole AND rolbypassrls)
     OR NOT EXISTS (SELECT FROM pg_roles WHERE oid=owner_id AND NOT (rolsuper OR rolcanlogin OR rolbypassrls))
     OR pg_has_role(owner_id,'USAGE,SET')
     OR (SELECT count(*) FROM pg_auth_members WHERE member=owner_id OR roleid=owner_id)<>1
     OR NOT EXISTS (SELECT FROM pg_auth_members WHERE roleid=owner_id AND member='postgres'::regrole
         AND grantor=10 AND admin_option AND NOT inherit_option AND NOT set_option)
     OR (SELECT version FROM public.studiamatch_version_certificacion) IS DISTINCT FROM '20261228031406'
     OR (SELECT array_agg(version::text ORDER BY version) FROM supabase_migrations.schema_migrations)
        IS DISTINCT FROM ARRAY['20261227182233','20261227184704','20261227190040','20261228023127','20261228031406']
  THEN RAISE EXCEPTION 'Destino incompatible'; END IF;
  IF NOT (raw IS JSON OBJECT WITH UNIQUE KEYS) THEN RAISE EXCEPTION 'JSON incompatible'; END IF;
  payload:=raw::jsonb;
  IF payload::text<>raw OR encode(sha256(convert_to(raw,'UTF8')),'hex')<>'${pin}'
  THEN RAISE EXCEPTION 'Corte incompatible'; END IF;
  PERFORM pg_advisory_xact_lock(28031406);
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.categories,catalogo_privado.courses,
    catalogo_privado.institution_profiles IN ACCESS SHARE MODE;
  IF (SELECT count(*) FROM pg_class WHERE relnamespace='catalogo_privado'::regnamespace AND relkind='r'
        AND relname IN ('institutions','institution_profiles','categories','courses')
        AND relowner=owner_id AND relrowsecurity AND relforcerowsecurity)<>4
     OR EXISTS (SELECT FROM pg_class t CROSS JOIN pg_roles r
         WHERE t.relnamespace='catalogo_privado'::regnamespace AND t.relkind='r'
           AND r.rolname IN ('anon','authenticated','service_role','authenticator','supabase_storage_admin','supabase_realtime_admin')
           AND (has_schema_privilege(r.oid,t.relnamespace,'USAGE,CREATE')
             OR has_table_privilege(r.oid,t.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')))
     OR EXISTS (SELECT FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid WHERE c.relnamespace='catalogo_privado'::regnamespace)
     OR EXISTS (SELECT FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
         WHERE c.relnamespace='catalogo_privado'::regnamespace AND NOT t.tgisinternal)
     OR EXISTS (SELECT FROM pg_class c,LATERAL aclexplode(c.relacl) a
         WHERE c.relnamespace='catalogo_privado'::regnamespace AND a.grantee<>owner_id)
  THEN RAISE EXCEPTION 'Perfil incompatible'; END IF;
  SELECT array_agg(m ORDER BY oid) INTO prior FROM pg_auth_members m;
  IF NOT EXISTS (SELECT FROM catalogo_privado.institutions) AND NOT EXISTS (SELECT FROM catalogo_privado.institution_profiles) THEN
    GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
    SET LOCAL ROLE sm_catalog_owner;
    LOCK TABLE catalogo_privado.institutions,catalogo_privado.institution_profiles IN ACCESS EXCLUSIVE MODE;
    CREATE POLICY carga ON catalogo_privado.institutions FOR INSERT TO sm_catalog_owner WITH CHECK (NOT is_active);
    CREATE POLICY carga ON catalogo_privado.institution_profiles FOR INSERT TO sm_catalog_owner WITH CHECK (NOT is_active);
    INSERT INTO catalogo_privado.institutions
      SELECT x.* FROM jsonb_array_elements(payload->'institutions') r
        CROSS JOIN LATERAL jsonb_populate_record(NULL::catalogo_privado.institutions,r||'{"is_active":false}'::jsonb) x;
    INSERT INTO catalogo_privado.institution_profiles
      SELECT x.* FROM jsonb_array_elements(payload->'profiles') r
        CROSS JOIN LATERAL jsonb_populate_record(NULL::catalogo_privado.institution_profiles,r||'{"is_active":false}'::jsonb) x;
    DROP POLICY carga ON catalogo_privado.institution_profiles;
    DROP POLICY carga ON catalogo_privado.institutions;
    SET LOCAL ROLE NONE;
    REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  END IF;
  SELECT (${receiptSQL(pin)}) INTO result;
  IF result->'verified' IS DISTINCT FROM 'true'::jsonb
     OR (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM prior
     OR EXISTS (SELECT FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid WHERE c.relnamespace='catalogo_privado'::regnamespace)
  THEN RAISE EXCEPTION 'Corte discrepante'; END IF;
EXCEPTION WHEN OTHERS THEN
  RAISE EXCEPTION 'Carga privada rechazada';
END
$carga$;`;
}
