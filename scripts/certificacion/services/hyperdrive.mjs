import { certificationTarget } from '../../../admin/cloudflare/targets.mjs';
import { grants } from './identity.mjs';

export const bindingName=scope=>'CERT_HYPERDRIVE_'+scope.toUpperCase();
const configurationId=value=>typeof value==='string' && /^[0-9a-f]{32}$/.test(value);
const certificateId=value=>typeof value==='string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value);

// Proyección sin secretos del origen cotejado por el custodio. El binding
// por sí solo no permite consultar el ID, la CA ni la política del pool.
export function validOrigin(scope,row){
  return Object.hasOwn(grants,scope) && !!row && Object.keys(row).length===9 &&
    configurationId(row.id) && row.host==='db.'+certificationTarget.project+'.supabase.co' &&
    row.port===5432 && row.database==='postgres' && row.user==='sm_cert_'+scope+'_client' &&
    row.sslmode==='verify-full' && certificateId(row.caId) && row.cacheDisabled===true && row.maxSize===5;
}

// Previa privada de montaje: contrastar las cinco lecturas con los cinco
// descriptores. No publicar, imprimir ni incluir las respuestas originales.
export function verifyDeployment(rows){
  const scopes=Object.keys(grants);
  if(!Array.isArray(rows)||rows.length!==scopes.length||
     new Set(rows.map(r=>r?.bindingId)).size!==scopes.length||
     new Set(rows.map(r=>r?.origin?.caId)).size!==1||
     !scopes.every(scope=>rows.some(r=>r?.service===scope && r.binding===bindingName(scope) &&
       validOrigin(scope,r.origin) && r.bindingId===r.origin.id)))throw Error('Montaje no acreditado');
  return true;
}
