import { configured, digest, inviteQuota, trustedQuotaIp } from './free.js';
import { certificationTarget } from './targets.mjs';
import { invitationPage, privateHeaders } from './invite-page.mjs';
import { qrRows } from './invite-qr.mjs';

const { origin, project, sessionPrefix } = certificationTarget;
const endpoint = 'https://' + project + '.supabase.co/auth/v1';
const path = '/admin/login?alta=1';
const uuid = value => typeof value === 'string' && /^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(value);
const exact = (object, keys) => !!object && Object.keys(object).length === keys.length &&
  keys.every(key => typeof object[key] === 'string');
const deny = status => new Response(null, { status, headers: privateHeaders });
const requireValid = ok => { if (!ok) throw new Error(); };

const version='20261228144341';
function enabledFor(env,recovery){
  if(env.CERT_PANEL_VERSION!==version)return false;
  if(recovery)return true;
  return ['ready','command','render'].every(name=>typeof env.CERT_PANEL?.[name]==='function')
    && ['ready','deadline','send','complete'].every(name=>typeof env.CERT_ENROL?.[name]==='function');
}

async function input(request) {
  const reader = request.body.getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let text = '', bytes = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    bytes += value.byteLength;
    requireValid(bytes <= 2048);
    text += decoder.decode(value, { stream: true });
  }
  const value = JSON.parse(text + decoder.decode());
  const fields = { invite: ['step', 'token_hash'], password: ['step', 'ticket', 'password'], totp: ['step', 'ticket', 'code'] };
  requireValid(Object.hasOwn(fields, value.step) && exact(value, fields[value.step]));
  if (value.step === 'invite') requireValid(/^[A-Za-z0-9_-]{32,128}$/.test(value.token_hash));
  else {
    requireValid(/^[a-f0-9]{32}\.[a-f0-9]{64}$/.test(value.ticket));
    if (value.step === 'password') requireValid(value.password.length >= 12 && value.password.length <= 128);
    else requireValid(/^[0-9]{6}$/.test(value.code));
  }
  return value;
}

// Only tokens returned directly by the pinned Auth service and validated
// through GET /user reach this check. No bearer from the browser is accepted.
function claims(token, user, level) {
  const parts = token.split('.');
  requireValid(parts.length === 3 && parts.every(part => /^[A-Za-z0-9_-]+$/.test(part)));
  const jwt = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
  requireValid(jwt.iss === endpoint && jwt.sub === user.id && uuid(jwt.session_id)
    && jwt.aud === 'authenticated' && jwt.role === 'authenticated' && jwt.aal === level
    && Number.isSafeInteger(jwt.exp) && jwt.exp * 1000 > Date.now());
  if (level === 'aal2') requireValid(jwt.amr?.some(entry => entry.method === 'totp'));
  return jwt;
}

function identity(user, prior) {
  requireValid((user.factors == null || Array.isArray(user.factors)) && uuid(user.id) && user.aud === 'authenticated' && user.role === 'authenticated'
    && typeof user.email === 'string' && user.email.trim() && !user.is_anonymous && !user.new_email
    && Date.parse(user.invited_at) <= Date.now() && Date.parse(user.email_confirmed_at) <= Date.now()
    && (!prior || (user.id === prior.id && user.email === prior.email)));
  return user;
}

const weak = Symbol(), wrong = Symbol();
function auth(env, transport, current) {
  return async (method, route, token, body) => {
    requireValid(current());
    const headers = { apikey: env.SUPABASE_FREE_PUBLISHABLE_KEY, 'Content-Type': 'application/json',
      'X-Supabase-Api-Version': '2024-01-01' };
    if (token) headers.Authorization = 'Bearer ' + token;
    const request = new Request(endpoint + route, { method, headers, body: JSON.stringify(body),
      redirect: 'error', cache: 'no-store', credentials: 'omit', signal: AbortSignal.timeout(10000) });
    const response = await transport(request);
    requireValid(!response.redirected && (!response.url || response.url === request.url)
      && response.headers.get('content-type')?.split(';')[0] === 'application/json');
    const data = await response.json();
    requireValid(current());
    const code = typeof data.code === 'string' ? data.code : data.error_code;
    if (response.status === 422 && method === 'PUT' && code === 'weak_password') throw weak;
    if ([400,403,422].includes(response.status) && route.endsWith('/verify') && token
        && code === 'mfa_verification_failed') throw wrong;
    requireValid(response.ok && !data.error && !data.error_code);
    return data;
  };
}

// Mounted only by certification-free.mjs. A separate owner name never selects
// a panel object. Only one volatile continuation can be consumed per step.
export function withInvitation(normal, transport = request => fetch(request), target = certificationTarget) {
  class AdminSession extends normal.AdminSession {
    #env;
    #pending;
    #timer;
    constructor(ctx, env) {
      super(ctx, env);
      this.#env = env;
    }

    async invitation(value, route, ip, recovery = false) {
      const env = this.#env;
      if(!enabledFor(env,recovery))return deny(503);
      const first = value.step === 'invite';
      const state = first ? { recovery, until: Math.min(Date.now() + 300000, Date.parse(env.ADMIN_RPC_SIGNING_VALID_UNTIL)) }
        : this.#pending;
      if (first ? this.#pending : !state || state.recovery!==recovery || state.step !== value.step || state.ticket !== value.ticket) return deny(409);
      this.#pending = undefined;
      clearTimeout(this.#timer);
      const current = () => Date.now() < state.until;
      const call = auth(env, transport, current);
      const advance = async (step, extra = {}) => {
        requireValid(await configured(env, target) && current());
        const ticket = route + '.' + crypto.randomUUID().replaceAll('-', '') + crypto.randomUUID().replaceAll('-', '');
        this.#pending = { ...state, ticket, step };
        this.#timer = setTimeout(() => { this.#pending = undefined; }, state.until - Date.now());
        return Response.json({ step, ticket, ...extra }, { headers: privateHeaders });
      };
      try {
        requireValid(current());
        const quota = await inviteQuota(env, target, ip, state.id);
        if (quota !== true) return deny(quota.status);
        if (first) {
          // Un binding RPC puede parecer presente aunque el destino no responda.
          if (!recovery) {
            const ready=await Promise.all([env.CERT_PANEL.ready(),env.CERT_ENROL.ready()]).catch(()=>[]);
            if(ready.length!==2 || ready.some(v=>v!==version) || !current())return deny(503);
          }
          const result = await call('POST', '/verify', null, { type: recovery?'recovery':'invite', token_hash: value.token_hash });
          requireValid(typeof result.access_token === 'string' && result.access_token);
          const user = identity(await call('GET', '/user', result.access_token), identity(result.user));
          const jwt = claims(result.access_token, user, 'aal1');
          state.until = Math.min(state.until, jwt.exp * 1000);
          Object.assign(state, { id: user.id, email: user.email, token: result.access_token, session: jwt.session_id });
          if(recovery){
            const verified=user.factors?.filter(f=>f.status==='verified');
            requireValid(verified?.length===1 && verified[0].factor_type==='totp' && uuid(verified[0].id));
            state.factor=verified[0].id;
            return await advance('totp');
          }
          requireValid((user.factors ?? []).length===0);
          return await advance('password');
        }
        const user = identity(await call('GET', '/user', state.token), state);
        const reset=recovery && value.step==='password';
        requireValid(claims(state.token,user,reset?'aal2':'aal1').session_id===state.session);
        if(recovery){
          const factors=user.factors.filter(f=>f.status==='verified');
          requireValid(factors.length===1 && factors[0].id===state.factor && factors[0].factor_type==='totp');
          if(reset){
            identity(await call('PUT','/user',state.token,{password:value.password}),state);
            return Response.json({step:'done'},{headers:privateHeaders});
          }
        }
        if (value.step === 'password') {
          requireValid((user.factors ?? []).length === 0);
          identity(await call('PUT', '/user', state.token, { password: value.password }), state);
          const factor = await call('POST', '/factors', state.token, { factor_type: 'totp', issuer: 'StudiaMatch' });
          requireValid(uuid(factor.id) && factor.type === 'totp');
          state.factor = factor.id;
          return await advance('totp', { qr: qrRows(factor.totp.secret) });
        }
        requireValid(recovery || (user.factors ?? []).every(f =>
          f.id === state.factor && f.factor_type === 'totp' && f.status === 'unverified'));
        const base = '/factors/' + state.factor;
        const challenge = await call('POST', base + '/challenge', state.token, {});
        requireValid(uuid(challenge.id));
        const result = await call('POST', base + '/verify', state.token, { challenge_id: challenge.id, code: value.code });
        requireValid(typeof result.access_token === 'string' && result.access_token);
        const verified = identity(await call('GET', '/user', result.access_token), state);
        const jwt = claims(result.access_token, verified, 'aal2');
        const factors = verified.factors.filter(f => f.status === 'verified');
        requireValid(jwt.session_id === state.session && factors.length === 1 && factors[0].id === state.factor
          && factors[0].factor_type === 'totp' && await configured(env, target) && current());
        if(recovery){
          state.token=result.access_token;
          state.until=Math.min(state.until,jwt.exp*1000);
          return await advance('password');
        }
        requireValid(enabledFor(env,false) && current());
        // El servicio solo confirma tras el COMMIT de la membresía y su auditoría.
        requireValid(await env.CERT_ENROL.complete(result.access_token,state.id,state.factor,state.session)===true && current());
        // Discard both tokens. Do not logout: the short-lived AMR evidence
        // must remain observable for the separate membership review.
        return Response.json({ step: 'done' }, { headers: privateHeaders });
      } catch (error) {
        if ((error === weak || error === wrong) && current()) {
          return advance(value.step, { retry: true });
        }
        return deny(first ? 403 : 409);
      }
    }
  }

  async function handle(request, env) {
    try {
      const url = new URL(request.url);
      const recovery=url.searchParams.has('recuperar');
      if (url.pathname !== '/admin/login' || (!url.searchParams.has('alta') && !recovery)) return normal.fetch(request, env);
      if (request.url !== origin + (recovery?'/admin/login?recuperar=1':path) || target.origin !== origin || target.project !== project
          || request.headers.has('authorization')) return deny(403);
      const enabled = await configured(env, target) && enabledFor(env,recovery);
      if (request.method === 'GET') return invitationPage(enabled,recovery);
      if (!enabled) return deny(503);
      if (request.method !== 'POST' || request.headers.get('origin') !== origin
          || request.headers.get('sec-fetch-site') !== 'same-origin' || request.headers.has('cookie')
          || request.headers.get('content-type') !== 'application/json') return deny(403);
      const ip = trustedQuotaIp(request);
      if (!ip) return deny(503);
      let data;
      try { data = await input(request); } catch { return deny(400); }
      const route = data.ticket?.split('.')[0] ?? crypto.randomUUID().replaceAll('-', '');
      const ns = env.ADMIN_SESSIONS;
      const id = ns.idFromName(sessionPrefix + 'invite:' + await digest(route));
      const response = await ns.get(id).invitation(data, route, ip,recovery);
      return await configured(env, target) ? response : deny(503);
    } catch {
      return deny(503);
    }
  }
  return { AdminSession, fetch: handle };
}
