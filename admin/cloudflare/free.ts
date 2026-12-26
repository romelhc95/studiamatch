import { AuthClient, type SupabaseClient } from '@supabase/supabase-js';
import { supabaseAdapter, type SignedRolePort } from '../supabase-adapter.js';
import { createAccess, origin } from './access.mjs';
import { adminSessionPort } from './session.mjs';

const project = 'aqrldlmlszjtgpqiegaa';
const free = 'https://' + project + '.supabase.co';
const roleName = 'admin_current_user_role';
const uuid = '[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}';
const subjectId = new RegExp('^' + uuid + '$');
const factorPath = new RegExp('^POST /auth/v1/factors/' + uuid + '/(challenge|verify)$');
const authRoutes = new Set([
  'POST /auth/v1/token?grant_type=password',
  'GET /auth/v1/user',
  'POST /auth/v1/logout?scope=local',
]);

type Transport = (request: Request) => Promise<Response>;
type Settings = {
  SUPABASE_FREE_URL: string;
  SUPABASE_FREE_PUBLISHABLE_KEY: string;
  SUPABASE_FREE_PUBLISHABLE_KEY_SHA256: string;
  ADMIN_RPC_SIGNING_SECRET: string;
  ADMIN_RPC_SIGNING_KEY_ID: string;
  ADMIN_RPC_SIGNING_VALID_UNTIL: string;
  ADMIN_SESSION_SECRET: string;
  ADMIN_QUOTA_SECRET: string;
  ADMIN_QUOTA: { fetch: Transport };
  ADMIN_SESSIONS: { idFromName: (key: string) => unknown; get: (id: unknown) => unknown };
};

function config(env: Settings) {
  if (!env) return null;
  const apiKey = env.SUPABASE_FREE_PUBLISHABLE_KEY;
  const keyId = env.ADMIN_RPC_SIGNING_KEY_ID;
  const deadline = env.ADMIN_RPC_SIGNING_VALID_UNTIL;
  const secrets = [env.ADMIN_RPC_SIGNING_SECRET, env.ADMIN_SESSION_SECRET, env.ADMIN_QUOTA_SECRET];
  if (env.SUPABASE_FREE_URL !== free
      || typeof apiKey !== 'string' || !/^sb_publishable_[A-Za-z0-9_-]{20,128}$/.test(apiKey)
      || typeof env.SUPABASE_FREE_PUBLISHABLE_KEY_SHA256 !== 'string'
      || !/^[a-f0-9]{64}$/.test(env.SUPABASE_FREE_PUBLISHABLE_KEY_SHA256)
      || typeof keyId !== 'string' || !/^[A-Za-z0-9._-]{1,32}$/.test(keyId)
      || typeof deadline !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(deadline)
      || secrets.some(value => typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value))
      || new Set(secrets).size !== 3 || typeof env.ADMIN_QUOTA?.fetch !== 'function'
      || typeof env.ADMIN_SESSIONS?.idFromName !== 'function'
      || typeof env.ADMIN_SESSIONS?.get !== 'function') return null;
  const expires = Date.parse(deadline);
  if (!Number.isFinite(expires) || expires <= Date.now()
      || new Date(expires).toISOString().slice(0, 19) !== deadline.slice(0, 19)) return null;
  return { apiKey, pin: env.SUPABASE_FREE_PUBLISHABLE_KEY_SHA256, keyId, expires, signing: secrets[0], session: secrets[1], quota: secrets[2],
    counter: env.ADMIN_QUOTA, namespace: env.ADMIN_SESSIONS };
}

type Config = NonNullable<ReturnType<typeof config>>;

async function hmac(secret: string, text: string) {
  // The gateway stores the hexadecimal string as text. Its UTF-8 bytes are the key.
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey('raw', encoder.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const bytes = await crypto.subtle.sign('HMAC', key, encoder.encode(text));
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, '0')).join('');
}

function hasIngress(request: Request) {
  const cf = (request as Request & { cf?: { colo?: unknown } }).cf;
  return !!cf && typeof cf === 'object' && !Array.isArray(cf)
    && Object.hasOwn(cf, 'colo') && typeof cf.colo === 'string' && Boolean(cf.colo.trim());
}

export function trustedQuotaIp(request: Request) {
  // Only Cloudflare's direct ingress supplies this header. Never use forwarding headers.
  if (!hasIngress(request) || request.headers.has('cf-worker')
      || request.headers.has('cf-ew-via')) return null;
  const ip = request.headers.get('CF-Connecting-IP')?.trim();
  if (!ip || ip.length > 45) return null;
  if (/^(?:\d{1,3}\.){3}\d{1,3}$/.test(ip)) {
    return ip.split('.').every(part => String(Number(part)) === part && Number(part) <= 255) ? ip : null;
  }
  if (!ip.includes(':') || !/^[a-f0-9:.]+$/i.test(ip)) return null;
  try {
    return new URL('https://[' + ip + ']/').hostname.slice(1, -1);
  } catch {
    return null;
  }
}

type QuotaKey = { kind: 'login-ip'; ip: string; email: string }
  | { kind: 'mfa' | 'rpc-read'; subject: string };

async function checkQuota(settings: Config, key: QuotaKey): Promise<true | Response> {
  const headers = { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' };
  try {
    const identity = key.kind === 'login-ip' ? key.ip : key.subject;
    const digest = await hmac(settings.quota, key.kind + ':' + identity);
    const counters: { kind: string; digest: string; shard?: string }[] = [{ kind: key.kind, digest }];
    if (key.kind === 'login-ip') {
      const account = await hmac(settings.quota, 'login-account-ip:' + key.email + ':' + key.ip);
      counters.push({ kind: 'login-account-ip', digest: account, shard: digest });
    }
    const response = await settings.counter.fetch(new Request('https://admin-quota.internal/check', {
      method: 'POST', redirect: 'error', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ counters }),
    }));
    if (!response.redirected && response.status === 200) {
      const result = await response.json();
      if (result?.allowed === true && Date.now() < settings.expires) return true;
    }
    if (!response.redirected && response.status === 429) {
      const retry = Number(response.headers.get('Retry-After'));
      if (Number.isInteger(retry) && retry >= 1 && retry <= 86400) {
        return new Response(null, { status: 429, headers: { ...headers, 'Retry-After': String(retry) } });
      }
    }
  } catch {
    // Do not expose the counter's error, request data or secrets.
  }
  return new Response(null, { status: 503, headers });
}

export async function digest(value: string) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, '0')).join('');
}

export async function configured(env: Settings & { ADMIN_CERTIFICATION_ENABLED?: string; ADMIN_CERTIFICATION_ORIGIN?: string }) {
  if (env?.ADMIN_CERTIFICATION_ENABLED !== 'true' || env.ADMIN_CERTIFICATION_ORIGIN !== origin) return false;
  const settings = config(env);
  return Boolean(settings && await digest(settings.apiKey) === settings.pin && Date.now() < settings.expires);
}

function signedRole(settings: Config, transport: Transport): SignedRolePort {
  return async ({ auth, subject, requestId, current }) => {
    const operation = roleName;
    const args = {};
    if (!subjectId.test(subject) || Date.now() >= settings.expires) return null;
    const { data, error } = await auth.getSession();
    const session = data?.session;
    if (error !== null || session?.user?.id !== subject || !session.access_token
        || !session.expires_at || session.expires_at * 1000 <= Date.now()) return null;
    // Check the actual token carried by this request, including after any SDK refresh.
    const verified = await auth.getUser(session.access_token);
    if (verified.error !== null || verified.data?.user?.id !== subject) return null;
    const assurance = await auth.mfa.getAuthenticatorAssuranceLevel(session.access_token);
    if (assurance.error !== null || assurance.data?.currentLevel !== 'aal2'
        || !current()) return null;
    const quota = await checkQuota(settings, { kind: 'rpc-read', subject });
    if (quota !== true || !current()) return null;

    const issued = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const endpoint = [project, 'POST', 'admin_signed_rpc'];
    const actor = [subject, issued, nonce, settings.keyId];
    const payload = JSON.stringify(args);
    const [signature, payloadSignature] = await Promise.all([
      hmac(settings.signing, ['studiamatch-admin-rpc-v1', ...endpoint, ...actor].join('\n')),
      hmac(settings.signing, ['studiamatch-admin-rpc-payload-v1', ...endpoint,
        operation, ...actor, payload].join('\n')),
    ]);
    if (!current() || Date.now() >= settings.expires || session.expires_at * 1000 <= Date.now()) return null;
    const response = await transport(new Request(free + '/rest/v1/rpc/admin_signed_rpc', {
      method: 'POST', redirect: 'error', cache: 'no-store',
      headers: {
        apikey: settings.apiKey, Authorization: 'Bearer ' + session.access_token,
        'Content-Type': 'application/json',
        'x-studiamatch-admin-rpc-key-id': settings.keyId,
        'x-studiamatch-admin-rpc-actor': subject,
        'x-studiamatch-admin-rpc-issued-at': issued,
        'x-studiamatch-admin-rpc-nonce': nonce,
        'x-studiamatch-admin-rpc-signature': signature,
        'x-studiamatch-admin-rpc-payload-signature': payloadSignature,
      },
      body: JSON.stringify({ p_rpc_name: operation, p_args: args, p_signed_payload: payload }),
    }));
    if (response.status !== 200 || response.redirected) return null;
    const role = await response.json();
    if (role !== 'admin' || !current() || Date.now() >= settings.expires) return null;
    return { operation, subject, requestId, signature: 'verified',
      quota: { subject, status: 'consumed' }, role };
  };
}

function authClient(settings: Config, transport: Transport): Pick<SupabaseClient, 'auth'> {
  const auth = new AuthClient({
    url: free + '/auth/v1', headers: { apikey: settings.apiKey },
    storageKey: crypto.randomUUID(), persistSession: false, autoRefreshToken: false,
    detectSessionInUrl: false, debug: false,
    async fetch(input, init) {
      // Never forward external URLs or propagate transport exceptions to SDK diagnostics.
      try {
        const request = new Request(input, { ...init, redirect: 'error', cache: 'no-store' });
        const url = new URL(request.url);
        const route = request.method + ' ' + url.pathname + url.search;
        if (url.origin === free && !url.username && !url.password && !url.hash
            && (authRoutes.has(route) || factorPath.test(route))) {
          const response = await transport(request);
          if (!response.redirected && response.ok) return response;
        }
      } catch {
        // Only the fixed failure below may reach the SDK.
      }
      return Response.json({ code: 'bad_request', msg: 'Access denied' }, { status: 400 });
    },
  });
  return { auth };
}

type Flow = { binding: string; expires: number; revision: number };

// Only pending tickets use this synchronous transaction. Active sessions always use SQLite.
function flowStore() {
  let rows = new Map<string, Flow>();
  return (work: (tx: {
    get: (key: string) => Flow | undefined;
    insert: (key: string, row: Flow) => void;
    advance: (key: string) => void;
    remove: (key: string) => void;
    expire: (now: number) => void;
  }) => unknown) => {
    const next = new Map(rows);
    const result = work({
      get: key => next.get(key),
      insert(key, row) {
        if (next.has(key)) throw new Error('Duplicate ticket');
        next.set(key, row);
      },
      advance(key) {
        const row = next.get(key);
        if (!row) throw new Error('Missing ticket');
        next.set(key, { ...row, revision: row.revision + 1 });
      },
      remove: key => next.delete(key),
      expire(now) {
        for (const [key, row] of next) if (row.expires <= now) next.delete(key);
      },
    });
    rows = next;
    return result;
  };
}

// Private to one isolate. A lost reference cannot be reconstructed from a cookie or SQLite.
function custody(secret: string) {
  const entries = new Map<string, { handle: unknown; expires: number; timer: ReturnType<typeof setTimeout> }>();
  const slot = (key: string) => hmac(secret, 'studiamatch-admin-session-v1\n' + key);
  function remove(key: string) {
    const entry = entries.get(key);
    if (entry) clearTimeout(entry.timer);
    entries.delete(key);
    return entry;
  }
  function live(entry: ReturnType<typeof remove>) {
    return entry && entry.expires > Date.now() ? entry.handle : undefined;
  }
  return {
    expire(now: number) {
      for (const [key, entry] of entries) if (entry.expires <= now) remove(key);
      return true;
    },
    async put(key: string, handle: unknown, expires: number) {
      const id = await slot(key);
      const delay = expires - Date.now();
      if (!Number.isSafeInteger(expires) || delay <= 0 || entries.has(id)) return false;
      const timer = setTimeout(() => entries.delete(id), delay);
      entries.set(id, { handle, expires, timer });
      return true;
    },
    async take(key: string) {
      return live(remove(await slot(key)));
    },
    async get(key: string) {
      const id = await slot(key);
      const entry = entries.get(id);
      if (entry && entry.expires <= Date.now()) remove(id);
      return live(entry);
    },
  };
}

// The access factory and its Auth clients are private to one owner.
type Owner = { issue: (binding: string, expires: number) => Promise<boolean> };
export function createCertificationAccess(env: Settings, transport: Transport = request => fetch(request), owner?: Owner) {
  const settings = config(env);
  if (!settings || typeof transport !== 'function') {
    return async (_request: Request) => new Response(null, { status: 503, headers: { 'Cache-Control': 'no-store' } });
  }
  const adapter = supabaseAdapter(() => authClient(settings, transport), signedRole(settings, transport));
  const admission = (trustedIp?: string) => ({
    login(request: Request, email: string) {
      const ip = owner ? trustedIp : trustedQuotaIp(request);
      if (!ip) return new Response(null, { status: 503, headers: { 'Cache-Control': 'private, no-store' } });
      return checkQuota(settings, { kind: 'login-ip', ip, email: email.toLowerCase() });
    },
    mfa(handle: Parameters<typeof adapter.admitTotp>[0], matches: (subject: string) => Promise<boolean>) {
      return adapter.admitTotp(handle, subject => {
        if (!subjectId.test(subject)) throw new Error('Identidad inválida');
        return checkQuota(settings, { kind: 'mfa', subject });
      }, matches);
    },
  });
  const ports = {
    now: Date.now,
    transaction: flowStore(), provider: custody(settings.session), adapter,
    sessionPort: owner ? () => owner : adminSessionPort(settings.namespace),
  };
  return async (request: Request, context?: { waitUntil: (job: Promise<boolean>) => void }, trustedIp?: string) => {
    if (await digest(settings.apiKey) !== settings.pin) {
      return new Response(null, { status: 503, headers: { 'Cache-Control': 'private, no-store' } });
    }
    const path = new URL(request.url).pathname;
    if (request.method === 'POST' && (path === '/access/login' || path === '/access/totp') && !(owner ? trustedIp : hasIngress(request))) {
      return new Response(null, { status: 503, headers: { 'Cache-Control': 'private, no-store' } });
    }
    const options = { ...ports, quota: admission(trustedIp), waitUntil: context?.waitUntil.bind(context) };
    return createAccess(options)(request);
  };
}
