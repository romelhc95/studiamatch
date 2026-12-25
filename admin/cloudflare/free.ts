import { AuthClient, type SupabaseClient } from '@supabase/supabase-js';
import { supabaseAdapter, type SignedRolePort } from '../supabase-adapter.js';
import { createAccess } from './access.mjs';
import { adminSessionPort } from './session.mjs';

const project = 'aqrldlmlszjtgpqiegaa';
const free = 'https://' + project + '.supabase.co';
const operation = 'admin_current_user_role';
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
      || typeof keyId !== 'string' || !/^[A-Za-z0-9._-]{1,32}$/.test(keyId)
      || typeof deadline !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(deadline)
      || secrets.some(value => typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value))
      || new Set(secrets).size !== 3 || typeof env.ADMIN_QUOTA?.fetch !== 'function'
      || typeof env.ADMIN_SESSIONS?.idFromName !== 'function'
      || typeof env.ADMIN_SESSIONS?.get !== 'function') return null;
  const expires = Date.parse(deadline);
  if (!Number.isFinite(expires) || expires <= Date.now()
      || new Date(expires).toISOString().slice(0, 19) !== deadline.slice(0, 19)) return null;
  return { apiKey, keyId, expires, signing: secrets[0], session: secrets[1], quota: secrets[2],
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

async function allowed(settings: Config, subject: string) {
  const digest = await hmac(settings.quota, 'rpc-read:' + subject);
  const response = await settings.counter.fetch(new Request('https://admin-quota.internal/check', {
    method: 'POST', redirect: 'error', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ counters: [{ kind: 'rpc-read', digest }] }),
  }));
  return response.status === 200 && (await response.json())?.allowed === true;
}

function signedRole(settings: Config, transport: Transport): SignedRolePort {
  return async ({ auth, subject, requestId }) => {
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
        || !await allowed(settings, subject)) return null;

    const issued = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const endpoint = [project, 'POST', 'admin_signed_rpc'];
    const actor = [subject, issued, nonce, settings.keyId];
    const payload = '{}';
    const [signature, payloadSignature] = await Promise.all([
      hmac(settings.signing, ['studiamatch-admin-rpc-v1', ...endpoint, ...actor].join('\n')),
      hmac(settings.signing, ['studiamatch-admin-rpc-payload-v1', ...endpoint,
        operation, ...actor, payload].join('\n')),
    ]);
    if (Date.now() >= settings.expires || session.expires_at * 1000 <= Date.now()) return null;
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
      body: JSON.stringify({ p_rpc_name: operation, p_args: {}, p_signed_payload: payload }),
    }));
    if (response.status !== 200 || response.redirected) return null;
    const role = await response.json();
    if ((role !== 'admin' && role !== 'user') || Date.now() >= settings.expires) return null;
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

// Private factory only. The Worker never routes an HTTP request to this function.
export function createCertificationAccess(env: Settings, transport: Transport = request => fetch(request)) {
  const settings = config(env);
  if (!settings || typeof transport !== 'function') {
    return async (_request: Request) => new Response(null, { status: 503, headers: { 'Cache-Control': 'no-store' } });
  }
  const adapter = supabaseAdapter(() => authClient(settings, transport), signedRole(settings, transport));
  const ports = {
    now: Date.now,
    transaction: flowStore(), provider: custody(settings.session), adapter,
    sessionPort: adminSessionPort(settings.namespace),
  };
  return async (request: Request, context?: { waitUntil: (job: Promise<boolean>) => void }) => {
    const options = { ...ports, waitUntil: context?.waitUntil.bind(context) };
    return createAccess(options)(request);
  };
}
