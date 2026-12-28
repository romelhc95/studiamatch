import { createHash } from 'node:crypto';
import { setTimeout as pause } from 'node:timers/promises';
import { pathToFileURL } from 'node:url';
import { priorVersion, profileVersion, flowVersion, certificationVersion } from '../../db/free-nueva.mjs';
import { pushVersion } from './migraciones.mjs';

const sha = text => createHash('sha256').update(text).digest('hex');
function check(ok) {
  if (!ok) throw new Error('Versión de certificación sin acreditar');
}

// Se comprueban ambos pines antes de construir la única URL permitida.
export function source(env) {
  const {CERT_NUEVA_URL:origin, CERT_NUEVA_PUBLICABLE:key} = env;
  check(typeof origin === 'string' && /^https:\/\/[a-z]{20}\.supabase\.co$/.test(origin) &&
    sha(origin)==='68d17ce5c633860eddc2808ab10a5f6892252ea196b4093012211906a7087700');
  check(typeof key === 'string' && /^sb_publishable_[a-zA-Z0-9_-]{20,}$/.test(key) &&
    sha(key)==='b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06');
  return {url:origin+'/rest/v1/studiamatch_version_certificacion?select=version&limit=2',key};
}

// La espera solo cubre la propagación inicial de la vista. Dos respuestas completas consecutivas.
export async function confirm(version,{url,key},send,wait=pause,now=()=>performance.now()) {
  check(version===certificationVersion);
  const until=now()+50000;
  let matches=0, latest=priorVersion;
  for (let attempt=1; attempt<=6; attempt++) {
    const remaining=Math.floor(until-now());
    check(remaining>0);
    const signal=AbortSignal.timeout(Math.min(4000,remaining));
    const response=await send(url,{
      method:'GET',redirect:'error',credentials:'omit',cache:'no-store',signal,
      headers:{apikey:key,Prefer:'count=exact',Accept:'application/json','Cache-Control':'no-cache'},
    });
    check(!signal.aborted && now()<until && response.url===url && !response.redirected &&
      !response.headers.has('location'));
    if (response.status===404 || response.status===503) {
      await response.body?.cancel();
      matches=0;
    } else {
      check(response.status===200 && response.headers.get('content-range')==='0-0/1' &&
        response.headers.get('content-type')?.split(';')[0].trim()==='application/json');
      const chunks=[];
      let size=0;
      for await (const part of response.body) {
        size+=part.length;
        check(size<=256);
        chunks.push(part);
      }
      const text=new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks));
      const row=/^[ \r\n\t]*\[[ \r\n\t]*\{[ \r\n\t]*"version"[ \r\n\t]*:[ \r\n\t]*"(\d{14})"[ \r\n\t]*\}[ \r\n\t]*\][ \r\n\t]*$/.exec(text);
      check(row && !signal.aborted && now()<until);
      check([priorVersion,profileVersion,flowVersion,version].includes(row[1]) && row[1]>=latest);
      latest=row[1];
      if (latest===version) {
        if (++matches===2) return attempt;
      }
    }
    if (attempt<6) await wait(matches ? 1000 : 5000);
  }
  check(false);
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {
    const version=pushVersion(process.env);
    const reads=await confirm(version,source(process.env),fetch);
    console.log('Versión de certificación confirmada',version,'GET',reads);
  } catch {
    console.error('Falta evidencia de la versión de certificación. Entrega detenida.');
    process.exitCode=1;
  }
}
