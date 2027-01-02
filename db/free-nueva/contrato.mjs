// Operación administrativa privada. Solo admite 006 durante la transición de membresías.
import { readFileSync } from 'node:fs';
import { guard,inventorySQL } from './perfiles.mjs';
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8');
const [,,pilot,https,canonical,types,quality,weekly,orders,night,visibility,inspection,sources,catalog,monitor,enrichment,publication]=JSON.parse(read('manifiesto.json')).native.migrations;
const {version,name,sha256}=pilot;
const precedent=guard.slice(guard.indexOf(' (SELECT array_agg'),guard.lastIndexOf(' AND (SELECT version'));
const history=precedent.replace("'20261228045454')","'20261228045454','"+version+"')")
  .replace(/'\]\s*$/, "', '"+version+':'+name+':1:'+sha256+"']");
export const serviceScope = `(SELECT count(*)=5 AND bool_and(
  NOT (r.rolsuper OR r.rolbypassrls OR r.rolcanlogin OR r.rolinherit OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication)
  AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid)
  AND NOT EXISTS(SELECT FROM pg_auth_members m JOIN pg_roles u ON m.member=u.oid WHERE m.roleid=r.oid
    AND NOT (u.rolname='postgres' AND m.admin_option AND NOT m.inherit_option AND NOT m.set_option)
    AND NOT (u.rolname=r.rolname||'_client' AND m.grantor='postgres'::regrole AND NOT m.admin_option
      AND NOT m.inherit_option AND m.set_option AND u.rolcanlogin AND NOT u.rolinherit
      AND NOT (u.rolsuper OR u.rolbypassrls OR u.rolcreaterole OR u.rolcreatedb OR u.rolreplication)
      AND NOT EXISTS(SELECT FROM pg_auth_members WHERE member=u.oid AND roleid<>r.oid)
      AND (SELECT count(*)=1 AND bool_and(a.grantor=10 AND a.member='postgres'::regrole
            AND a.admin_option AND NOT a.inherit_option AND NOT a.set_option)
           FROM pg_auth_members a WHERE a.roleid=u.oid)))
  AND NOT has_schema_privilege(r.oid,'catalogo_privado','CREATE')
  AND NOT has_schema_privilege(r.oid,'admin_privado','USAGE,CREATE')
  AND NOT EXISTS(SELECT FROM pg_class t WHERE t.relkind='r' AND t.relnamespace IN
    (to_regnamespace('admin_privado'),to_regnamespace('catalogo_privado')) AND
      has_any_column_privilege(r.oid,t.oid,'SELECT,UPDATE,INSERT,REFERENCES')))
 FROM pg_roles r WHERE r.rolname IN ('sm_cert_site','sm_cert_panel','sm_cert_flow','sm_cert_approve','sm_cert_enrol'))`;
const history008=history.replace("'"+version+"')","'"+version+"','"+https.version+"')")
  .replace(/'\]\s*$/, "', '"+https.version+':'+https.name+':1:'+https.sha256+"']");
const history009=history008.replace("'"+https.version+"')","'"+https.version+"','"+canonical.version+"')")
  .replace(/'\]\s*$/, "', '"+canonical.version+':'+canonical.name+':1:'+canonical.sha256+"']");
const history010=history009.replace("'"+canonical.version+"')","'"+canonical.version+"','"+types.version+"')")
  .replace(/'\]\s*$/, "', '"+types.version+':'+types.name+':1:'+types.sha256+"']");
const history011=history010.replace("'"+types.version+"')","'"+types.version+"','"+quality.version+"')")
  .replace(/'\]\s*$/, "', '"+quality.version+':'+quality.name+':1:'+quality.sha256+"']");
const history012=history011.replace("'"+quality.version+"')","'"+quality.version+"','"+weekly.version+"')")
  .replace(/'\]\s*$/, "', '"+weekly.version+':'+weekly.name+':1:'+weekly.sha256+"']");
const history013=history012.replace("'"+weekly.version+"')","'"+weekly.version+"','"+orders.version+"')")
  .replace(/'\]\s*$/, "', '"+orders.version+':'+orders.name+':1:'+orders.sha256+"']");
const history014=history013.replace("'"+orders.version+"')","'"+orders.version+"','"+night.version+"')")
  .replace(/'\]\s*$/, "', '"+night.version+':'+night.name+':1:'+night.sha256+"']");
const history015=history014.replace("'"+night.version+"')","'"+night.version+"','"+visibility.version+"')")
  .replace(/'\]\s*$/, "', '"+visibility.version+':'+visibility.name+':1:'+visibility.sha256+"']");
const history016=history015.replace("'"+visibility.version+"')","'"+visibility.version+"','"+inspection.version+"')")
  .replace(/'\]\s*$/, "', '"+inspection.version+':'+inspection.name+':1:'+inspection.sha256+"']");
export const httpsScope = `(${serviceScope} AND (SELECT count(*)=5 AND bool_and(
  (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT inherit_option AND NOT set_option)
   FROM pg_auth_members WHERE roleid=r.oid))
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol','sm_cert_panel','sm_cert_site','sm_cert_flow','sm_cert_approve'))
 AND (SELECT count(*) IN (0,5) AND coalesce(bool_and(NOT (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR rolinherit)
   AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
   AND (SELECT count(*)=1 AND bool_and(grantor=10 AND member='postgres'::regrole AND admin_option AND NOT set_option AND NOT inherit_option)
        FROM pg_auth_members WHERE roleid=r.oid)),true)
 FROM pg_roles r WHERE rolname IN ('sm_cert_enrol_client','sm_cert_panel_client','sm_cert_site_client','sm_cert_flow_client','sm_cert_approve_client')))`;
const guard008 = `(${httpsScope} AND ${inventorySQL}='1196d69664d19d57eeb371156aa19eb2e38ca76b575615a4d3d53670a7ac3402' AND ${history008}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const guard009 = `(${httpsScope} AND ${inventorySQL}='1774205611ef40fd90f602f389e7f69497733f33d5ffdf5668ae4c3fdbf3f4cf' AND ${history009}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard010 = `(${httpsScope} AND ${inventorySQL}='b064ef0223ecbb4673d0f9e6119f4c93d46c01005a22900d5f6a8a15e63d23e6' AND ${history010}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard011 = `(${httpsScope} AND ${inventorySQL}='b31566ac1f1e60fcd3d3d732dee7560ed6ceb3df42dcdf99acda41352634536b' AND ${history011}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard012 = `(${httpsScope} AND ${inventorySQL}='eec6858af324d5aeb93384724899cda57868b43220ec1ed8ecdcd92d11c9ce99' AND ${history012}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard013 = `(${httpsScope} AND ${inventorySQL}='b7bc5a8a0d76b25ac767a99ac43ad53c2c8c098852443b6deae12a16c613e4c8' AND ${history013}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard014 = `(${httpsScope} AND ${inventorySQL}='d668f61815c1cf3d080e6c1a5dacfce693ced4e721393ec43c3709f3fb225028' AND ${history014}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard015 = `(${httpsScope} AND ${inventorySQL}='da2295551d3b61ba9df121d36922bc64e31352c72b8f09b3d3a8e4d84deef205' AND ${history015}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const history017=history016.replace("'"+inspection.version+"')","'"+inspection.version+"','"+sources.version+"')")
  .replace(/'\]\s*$/, "', '"+sources.version+':'+sources.name+':1:'+sources.sha256+"']");
export const guard016 = `(${httpsScope} AND ${inventorySQL}='c54919db0ddb42bf4b33711650d8d9cd40a9bba00ca109edfad3f30639773838' AND ${history016}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
export const guard017 = `(${httpsScope} AND ${inventorySQL}='c57bbd548a38f4d5ed29fd103b2f198416517e0fd9fa25541763f61bd109d402' AND ${history017}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const history018=history017.replace("'"+sources.version+"')","'"+sources.version+"','"+catalog.version+"')")
  .replace(/'\]\s*$/, "', '"+catalog.version+':'+catalog.name+':1:'+catalog.sha256+"']");
export const guard018 = `(${httpsScope} AND ${inventorySQL}='45714305b60fb707441b4b52b1388ad51474e6b6066391d562f9992c13511a31' AND ${history018}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const history019=history018.replace("'"+catalog.version+"')","'"+catalog.version+"','"+monitor.version+"')")
  .replace(/'\]\s*$/, "', '"+monitor.version+':'+monitor.name+':1:'+monitor.sha256+"']");
export const guard019 = `(${httpsScope} AND ${inventorySQL}='24b47d8060c43695300a40ee4cf2f62f6c1e594a8481607af51e7d4bf31cf1f7' AND ${history019}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const history020=history019.replace("'"+monitor.version+"')","'"+monitor.version+"','"+enrichment.version+"')")
  .replace(/'\]\s*$/, "', '"+enrichment.version+':'+enrichment.name+':1:'+enrichment.sha256+"']");
export const guard020 = `(${httpsScope} AND ${inventorySQL}='cdf4d6ea236a90a399a666c5cb10cdf3250b31039b6a04eb333fa1136b3b0cff' AND ${history020}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const history021=history020.replace("'"+enrichment.version+"')","'"+enrichment.version+"','"+publication.version+"')")
  .replace(/'\]\s*$/, "', '"+publication.version+':'+publication.name+':1:'+publication.sha256+"']");
export const guard021 = `(${httpsScope} AND ${inventorySQL}='b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea' AND ${history021}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${https.version}')`;
const releaseGuard = `(${guard015} OR ${guard016} OR ${guard017} OR ${guard018} OR ${guard019} OR ${guard020} OR ${guard021})`;
export const nightGuard = `(${guard014} OR ${releaseGuard})`;
export const orderGuard = `(${guard013} OR ${nightGuard})`;
export const httpsGuard = `(${guard008} OR ${guard009} OR ${guard010} OR ${guard011} OR ${guard012} OR ${orderGuard})`;
const guard007 = `(${serviceScope} AND ${inventorySQL}='4fdff3f699b103c81dc700ac06ebf55ee20a7847f6c19e1adbda162877d96ed5' AND ${history}
 AND (SELECT version FROM public.studiamatch_version_certificacion)='${version}')`;
export const pilotGuard = `(${guard007} OR ${httpsGuard})`;
export const membershipGuard = `(${guard} OR ${pilotGuard})`;
export const pairSQL = `DO $pair$
DECLARE prior pg_auth_members[];
BEGIN
  SET LOCAL search_path=pg_catalog;
  SET LOCAL lock_timeout='2s';
  IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
    OR current_setting('transaction_isolation')<>'read committed'
    OR current_setting('server_version_num')::int/10000<>17
    OR NOT EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper AND rolcreaterole AND rolbypassrls)
  THEN RAISE EXCEPTION 'Operador privado requerido'; END IF;
  PERFORM pg_advisory_xact_lock(28031406);
  LOCK TABLE supabase_migrations.schema_migrations IN SHARE MODE;
  SELECT array_agg(m ORDER BY oid) INTO prior FROM pg_auth_members m;
  IF ${orderGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Esquema no acreditado'; END IF;
  GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
  SET LOCAL ROLE sm_catalog_owner;
  LOCK TABLE catalogo_privado.institutions,catalogo_privado.institution_profiles,catalogo_privado.pair_event IN ACCESS EXCLUSIVE MODE;
  SET LOCAL ROLE NONE;
  REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
  IF ${orderGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva tras bloqueo'; END IF;
  ${read('operar.sql')}
  IF (SELECT array_agg(m ORDER BY oid) FROM pg_auth_members m) IS DISTINCT FROM prior
    OR ${orderGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva final'; END IF;
END $pair$;`;

// Solo custodio. La dirección y su huella se cotejan independientemente fuera de
// PG. Se recibe una reserva de un uso por parámetros locales a la transacción.
const ownerCommand=action=>`DO $first$
BEGIN
 SET LOCAL search_path=pg_catalog;
 IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
   OR current_setting('transaction_isolation')<>'read committed' OR ${pilotGuard} IS NOT TRUE
   OR current_setting('sm.expected_target',true) IS DISTINCT FROM encode(sha256(convert_to(concat_ws('|',
     'studiamatch-cert-v2',current_setting('cluster_name'),current_database(),
     'admin_privado.signing_keys'::regclass::oid::text),'UTF8')),'hex')
 THEN RAISE EXCEPTION 'Destino no verificado'; END IF;
 GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_admin_reader;
 PERFORM set_config('sm.reservation',catalogo_privado.enrol('${action}',current_setting('sm.owner_request')::jsonb)::text,true);
 SET LOCAL ROLE NONE;
 REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
 IF ${pilotGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva tras reserva'; END IF;
END $first$;`;
export const firstReservationSQL=ownerCommand('first');
// Solo si ya existe una única membresía de transición en 006.
export const identifyOwnerSQL=ownerCommand('identify');

// Solo custodio, con parámetros enlazados en la misma transacción. Sin instalación
// de firmantes ni modificación del permiso desde el portal.
export const orderDestinationSQL=`SELECT encode(sha256(convert_to(concat_ws('|','sm-pair-v1',
 current_setting('cluster_name'),current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),
 'UTF8')),'hex') AS target WHERE ${orderGuard}`;
// El custodio de lectura proyecta solo el testigo, la versión y la huella.
// Cada emisor debe obtener su propio cotejo, nunca credenciales del instalador.
export const orderObservationSQL=`SELECT json_build_object('target',probe.target,
 'schema',(SELECT version FROM public.studiamatch_esquema_certificacion),
 'pair',encode(sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8')),'hex'))
 FROM (${orderDestinationSQL}) probe CROSS JOIN catalogo_privado.institutions i
 JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
 WHERE i.id=$1::uuid AND i.is_active=p.is_active AND current_setting('transaction_read_only')='on'`;
export const proposeSQL=`DO $proposal$
BEGIN
 SET LOCAL search_path=pg_catalog;
 SET LOCAL lock_timeout='2s';
 PERFORM pg_advisory_xact_lock_shared(28031406);
 IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
   OR current_setting('transaction_isolation')<>'read committed' OR ${orderGuard} IS NOT TRUE
 THEN RAISE EXCEPTION 'Destino no acreditado'; END IF;
 GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_catalog_owner;
 PERFORM catalogo_privado.propose_order(current_setting('sm.command'),current_setting('sm.proofs')::jsonb);
 SET LOCAL ROLE NONE;
 REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
 IF ${orderGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva al proponer'; END IF;
END $proposal$;`;
export const orderReceiptSQL=`SELECT ref,operation,proposed,confirmed,consumed,expires,
 (SELECT phase FROM catalogo_privado.flow_batch WHERE batch=x.ref) AS phase,
 (SELECT outcome FROM catalogo_privado.flow_receipt WHERE batch=x.ref) AS outcome,
 EXISTS(SELECT FROM catalogo_privado.pair_event WHERE order_id=x.ref AND approval_hash=x.fingerprint) AS pair_event,
 EXISTS(SELECT FROM catalogo_privado.source_proposal WHERE approval_id=x.ref AND approved_by=x.human) AS origin_event
 FROM catalogo_privado.pilot_order x WHERE ref=$1::uuid AND fingerprint=decode($2,'hex') AND ${orderGuard}`;

// Puerto privado de custodia. La aplicación solo ve el resumen del plan.
export const prepareNightSQL=`DO $night$
BEGIN
 SET LOCAL search_path=pg_catalog;
 SET LOCAL lock_timeout='2s';
 PERFORM pg_advisory_xact_lock(28031406);
 IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
   OR current_setting('transaction_isolation')<>'read committed' OR ${nightGuard} IS NOT TRUE
 THEN RAISE EXCEPTION 'Se exige 014 o 015'; END IF;
 GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_catalog_owner;
 PERFORM catalogo_privado.night_prepare(current_setting('sm.plan')::jsonb);
 SET LOCAL ROLE NONE;
 REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
 IF ${nightGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva de plan'; END IF;
END $night$;`;

// Custodio de certificación exclusivamente. Leer para revisión y registrar la
// resolución son operaciones separadas. Ningún Worker recibe este contrato.
export const review015SQL=`SELECT d.request_id AS approval,n.digest AS plan,n.target,encode(n.human,'hex') AS authority,
 encode(sha256(convert_to(q.cut::text,'UTF8')),'hex') AS evidence,q.cut
 FROM catalogo_privado.pilot_night n CROSS JOIN catalogo_privado.decision d
 CROSS JOIN LATERAL (SELECT catalogo_privado.pilot_candidate(d.request_id,n.digest) cut OFFSET 0) q
 WHERE n.digest=$1 AND q.cut IS NOT NULL AND session_user='postgres'
 AND current_setting('transaction_read_only')='on' AND ${releaseGuard}`;

// El custodio obtiene los bytes del titular por un canal independiente de la
// orden. El recibo es la huella de esos bytes exactos, nunca un ID libre.
// Esta comprobación no autentica el canal ni sustituye al custodio de postgres.
export const release015SQL=`DO $release$
DECLARE raw text:=current_setting('sm.release',true);
        record_text text:=current_setting('sm.editorial',true);
        q jsonb; doc jsonb; stamp timestamptz; previous text;
BEGIN
 SET LOCAL search_path=pg_catalog;
 SET LOCAL lock_timeout='2s';
 IF (octet_length(raw)<=4096 AND raw IS JSON OBJECT WITH UNIQUE KEYS AND
     octet_length(record_text)<=4096 AND record_text IS JSON OBJECT WITH UNIQUE KEYS) IS NOT TRUE
 THEN RAISE EXCEPTION 'Falta orden o constancia editorial'; END IF;
 q:=raw::jsonb;
 doc:=record_text::jsonb;
 PERFORM pg_advisory_xact_lock(28031406);
 IF session_user<>'postgres' OR current_user<>session_user OR current_setting('role')<>'none'
   OR current_setting('transaction_isolation')<>'read committed' OR ${releaseGuard} IS NOT TRUE
   OR (q-ARRAY['plan','approval','action','authority','receipt','evidence','reason','until']='{}'
       AND q->>'action' IN ('publish','withdraw') AND jsonb_typeof(q->'reason')='string'
       AND jsonb_typeof(q->'approval')='string' AND q->>'approval'=((q->>'approval')::uuid)::text
       AND q->>'authority' ~ '^[0-9a-f]{64}$' AND q->>'receipt' ~ '^[0-9a-f]{64}$'
       AND q->>'evidence' ~ '^[0-9a-f]{64}$' AND CASE WHEN q->>'action'='publish'
       THEN jsonb_typeof(q->'until')='number' AND q->>'until' ~ '^[0-9]{13}$' ELSE NOT q?'until' END) IS NOT TRUE
 THEN RAISE EXCEPTION 'Resolución incompatible'; END IF;
 -- Misma reserva transitoria que membresia.mjs, aquí solo para lectura.
 GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_admin_reader;
 LOCK TABLE admin_privado.memberships IN SHARE MODE;
 SET LOCAL ROLE NONE;
 REVOKE sm_admin_reader FROM postgres GRANTED BY postgres;
 IF (q->>'receipt'=encode(sha256(convert_to(record_text,'UTF8')),'hex')
   AND jsonb_typeof(doc->'issuedAt')='number' AND doc->>'issuedAt' ~ '^[0-9]{13}$'
   AND EXISTS(SELECT FROM catalogo_privado.pilot_night n JOIN admin_privado.memberships m
     ON sha256(convert_to(m.user_id::text,'UTF8'))=n.human
     WHERE n.digest=q->>'plan' AND n.target=doc->>'target' AND n.mode='now' AND n.request IS NOT NULL
       AND m.active AND m.role='admin' AND m.account_status='ready'
       AND coalesce(m.generation::text,'legacy')=n.principals->>'generation'
       AND encode(n.human,'hex')=q->>'authority')) IS NOT TRUE
 THEN RAISE EXCEPTION 'Recibo o titular incompatible'; END IF;
 GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_catalog_owner;
 -- Vincular la nueva resolución también al cierre o a la publicación
 -- original. Retirar sigue siendo posible tras vencer la evidencia.
 IF q->>'action'='publish' THEN
   SELECT max(recorded_at) INTO stamp FROM catalogo_privado.pair_event WHERE NOT active;
 ELSE
   SELECT recorded_at,encode(receipt,'hex') INTO STRICT stamp,previous
   FROM catalogo_privado.pilot_release WHERE plan=q->>'plan' AND action='publish'
     AND approval=(q->>'approval')::uuid AND evidence=decode(q->>'evidence','hex')
     AND authority=decode(q->>'authority','hex');
 END IF;
 IF (doc=(q-'receipt')||jsonb_build_object('scope','certificacion-015','target',catalogo_privado.order_target(),
       'issuedAt',doc->'issuedAt','publication',previous)
     AND (doc->>'issuedAt')::bigint BETWEEN ceil(extract(epoch FROM stamp)*1000)
       AND floor(extract(epoch FROM clock_timestamp())*1000)) IS NOT TRUE
 THEN RAISE EXCEPTION 'Constancia ajena a la resolución'; END IF;
 INSERT INTO catalogo_privado.pilot_release(approval,action,plan,evidence,authority,receipt,reason,valid_until)
 VALUES((q->>'approval')::uuid,q->>'action',q->>'plan',decode(q->>'evidence','hex'),decode(q->>'authority','hex'),
        decode(q->>'receipt','hex'),q->>'reason',to_timestamp((q->>'until')::bigint/1000.0));
 SET LOCAL ROLE NONE;
 REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
 IF ${releaseGuard} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva de permisos'; END IF;
END $release$;`;
