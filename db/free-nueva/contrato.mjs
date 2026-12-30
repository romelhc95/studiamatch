// Operación administrativa privada. Solo admite 006 durante la transición de membresías.
import { readFileSync } from 'node:fs';
import { guard,inventorySQL } from './perfiles.mjs';
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8');
const [,,pilot,https,canonical,types,quality,weekly,orders,night]=JSON.parse(read('manifiesto.json')).native.migrations;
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
export const orderGuard = `(${guard013} OR ${guard014})`;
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
   OR current_setting('transaction_isolation')<>'read committed' OR ${guard014} IS NOT TRUE
 THEN RAISE EXCEPTION 'Se exige 014'; END IF;
 GRANT sm_catalog_owner TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres;
 SET LOCAL ROLE sm_catalog_owner;
 PERFORM catalogo_privado.night_prepare(current_setting('sm.plan')::jsonb);
 SET LOCAL ROLE NONE;
 REVOKE sm_catalog_owner FROM postgres GRANTED BY postgres;
 IF ${guard014} IS NOT TRUE THEN RAISE EXCEPTION 'Deriva de plan'; END IF;
END $night$;`;
