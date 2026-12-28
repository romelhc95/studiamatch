// Solo servidor. El puente privado debe confirmar cada transición en PG antes de devolverla.
const notices = {
  admin: 'Hay una nueva solicitud de información en cola',
  requester: 'Recibimos tu solicitud de información. Un asesor se pondrá en contacto contigo',
};
const consent = 'informacion-v1';
const uuid = value => typeof value === 'string' && /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/.test(value);
const mailbox = value => typeof value === 'string' && value.length <= 254 &&
  /^[a-z\d_+%-]+(?:\.[a-z\d_+%-]+)*@[a-z\d](?:[a-z\d-]*[a-z\d])?(?:\.[a-z\d](?:[a-z\d-]*[a-z\d])?)+$/i.test(value) &&
  value.indexOf('@') <= 64;

async function smallJSON(message, limit) {
  const size = message.headers.get('content-length');
  if (!/^application\/json(?:;\s*charset=utf-8)?$/i.test(message.headers.get('content-type') || '') ||
      (size !== null && (!/^\d+$/.test(size) || Number(size)>limit))) throw Error('Formato');
  const reader = message.body.getReader();
  const data = new Uint8Array(limit);
  let n = 0;
  try {
    while (true) {
      const {value,done} = await reader.read();
      if (done) break;
      if (n+value.length > limit) throw Error('Longitud');
      data.set(value,n);
      n += value.length;
    }
  } finally { await reader.cancel(); }
  return new TextDecoder('utf-8',{fatal:true}).decode(data.subarray(0,n));
}

function configured(env) {
  return ['quota','record','claim','finish'].every(k => typeof env.INFORMATION?.[k] === 'function') &&
    typeof env.RESEND_API_KEY === 'string' && /^[!-~]{10,256}$/.test(env.RESEND_API_KEY) &&
    mailbox(env.INFORMATION_FROM) && mailbox(env.INFORMATION_ADMIN);
}

// claim reserva exclusivamente queued -> sending. Nunca volver a enviar sending o uncertain.
// providerId no sale del transporte, solo se conserva una huella en el acuse.
export async function dispatchInformation(env, id, transport = fetch, now = Date.now) {
  if (!configured(env) || !uuid(id)) throw Error('Configuración');
  const port = env.INFORMATION;
  return Promise.allSettled(Object.entries(notices).map(async ([audience,text]) => {
    const attempt = crypto.randomUUID();
    const job = await port.claim({id,audience,attempt});
    if (!job) return;
    let ack = null;
    try {
      const to = audience === 'admin' ? env.INFORMATION_ADMIN : job.email;
      const time = now();
      if (!mailbox(to) || job.id !== id || job.audience !== audience || job.attempt !== attempt ||
          ![time,job.received,job.until].every(Number.isSafeInteger) ||
          time < job.received || job.until > job.received+86400000 || time >= job.until) return;
      const response = await transport('https://api.resend.com/emails', {
        method:'POST', credentials:'omit', redirect:'error', cache:'no-store',
        signal:AbortSignal.timeout(Math.min(5000,job.until-time)),
        headers:{ Authorization:'Bearer '+env.RESEND_API_KEY, 'Content-Type':'application/json',
          'Idempotency-Key':'information/'+id+'/'+audience },
        body:JSON.stringify({from:env.INFORMATION_FROM,to:[to],subject:'Solicitud de información',text}),
      });
      if (response.status !== 200 || response.redirected || response.headers.has('location')) return;
      const receipt = JSON.parse(await smallJSON(response,1024));
      if (uuid(receipt.id) && Object.keys(receipt).length === 1) {
        const bytes = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(receipt.id));
        ack = Array.from(new Uint8Array(bytes), x=>x.toString(16).padStart(2,'0')).join('');
      }
    } finally {
      await port.finish({id,audience,attempt,delivery:ack ? 'accepted' : 'uncertain',ack});
    }
  }));
}

export async function requestInformation(request, env, resolve, transport = fetch, now = Date.now, ctx) {
  const answer = status => Response.json({registered:status===201},{status,headers:{
    'Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
  }});
  try {
    const url = new URL(request.url);
    const h = request.headers;
    if (request.method !== 'POST' || url.protocol !== 'https:' || url.pathname !== '/api/informacion' ||
        url.search || h.get('origin') !== url.origin || h.has('authorization') || h.has('cookie') ||
        h.has('content-encoding') || (h.has('sec-fetch-site') && h.get('sec-fetch-site') !== 'same-origin')) return answer(403);
    if (!configured(env)) return answer(503);
    let payload;
    try {
      const raw = await smallJSON(request,1024);
      payload = JSON.parse(raw);
      if (!payload || JSON.stringify(payload)!==raw || Object.keys(payload).sort().join()!=='consent,email,reference' ||
          !mailbox(payload.email) || payload.consent !== consent || typeof payload.reference !== 'string' ||
          !/^[a-f0-9]{64}$/.test(payload.reference)) return answer(400);
    } catch { return answer(400); }
    const offer = resolve(payload.reference);
    if (!offer) return answer(409);
    const ip = h.get('CF-Connecting-IP');
    if (!ip || await env.INFORMATION.quota(ip,payload.email.toLowerCase()) !== true) return answer(429);
    if (!resolve(payload.reference)) return answer(409);
    // El puerto resuelve la decisión exacta y comprueba vigencia bajo bloqueo en request_information.
    const id = await env.INFORMATION.record({offer,id:crypto.randomUUID(),email:payload.email.toLowerCase(),consent});
    if (!uuid(id)) return answer(503);
    const work = dispatchInformation(env,id,transport,now);
    if (ctx?.waitUntil) ctx.waitUntil(work);
    else await work;
    return answer(201);
  } catch { return answer(503); }
}
