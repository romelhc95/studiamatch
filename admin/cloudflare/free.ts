import { controlPage } from './management.mjs';
import { panelResult } from './panel.mjs';
import { AuthClient, type SupabaseClient } from '@supabase/supabase-js';
import { supabaseAdapter, type SignedRolePort } from '../supabase-adapter.js';
import { createAccess } from './access.mjs';
import { certificationTarget, productionTarget } from './targets.mjs';
import type { DecisionPort } from './decision.js';
import { readQueue, type QueueOperation, type QueueRequest } from './queue.js';
import { informationQueue } from './information-queue.mjs';
import { adminSessionPort } from './session.mjs';

type Target = typeof certificationTarget | typeof productionTarget;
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
type Settings = Record<string, unknown>;
type Namespace = { idFromName: (key: string) => unknown; get: (id: unknown) => unknown };

function config(env: Settings, target: Target) {
  if (!env || env[target.enabled] !== 'true' || env[target.originKey] !== target.origin) return null;
  // Keep the other environment's bindings and credentials out of this worker.
  const mixed = Object.keys(env).some(key =>
    (key.startsWith('SUPABASE_') && !key.startsWith(target.supabase))
    || (target.admin === 'ADMIN_'
      ? key.startsWith('ADMIN_PRO_')
      : key.startsWith('ADMIN_') && !key.startsWith(target.admin)));
  if (mixed) return null;

  const endpoint = 'https://' + target.project + '.supabase.co';
  const apiKey = env[target.supabase + 'PUBLISHABLE_KEY'];
  const pin = env[target.supabase + 'PUBLISHABLE_KEY_SHA256'];
  const keyId = env[target.admin + 'RPC_SIGNING_KEY_ID'];
  const deadline = env[target.admin + 'RPC_SIGNING_VALID_UNTIL'];
  const materialPin = env[target.admin + 'MATERIAL_SHA256'];
  const secrets = ['RPC_SIGNING_SECRET', 'SESSION_SECRET', 'QUOTA_SECRET']
    .map(name => env[target.admin + name]);
  const counter = env[target.admin + 'QUOTA'] as { fetch: Transport } | undefined;
  const namespace = env[target.admin + 'SESSIONS'] as Namespace | undefined;
  if (env[target.supabase + 'URL'] !== endpoint
      || typeof apiKey !== 'string' || !/^sb_publishable_[A-Za-z0-9_-]{20,128}$/.test(apiKey)
      || pin !== target.keyPin
      || typeof materialPin !== 'string' || !/^[a-f0-9]{64}$/.test(materialPin)
      || typeof keyId !== 'string' || !/^[A-Za-z0-9._-]{1,32}$/.test(keyId)
      || typeof deadline !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(deadline)
      || !secrets.every(value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value))
      || new Set(secrets).size !== 3 || typeof counter?.fetch !== 'function'
      || typeof namespace?.idFromName !== 'function' || typeof namespace?.get !== 'function') return null;
  const expires = Date.parse(deadline);
  if (!Number.isFinite(expires) || expires <= Date.now()
      || new Date(expires).toISOString().slice(0, 19) !== deadline.slice(0, 19)) return null;
  const [signing, session, quota] = secrets as string[];
  return { target, endpoint, apiKey, materialPin, keyId, expires, signing, session, quota, counter, namespace };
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
  | { kind: 'mfa' | 'rpc-read' | 'rpc-write'; subject: string };

async function checkQuota(settings: Config, key: QuotaKey): Promise<true | Response> {
  const headers = { 'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer' };
  try {
    const identity = key.kind === 'login-ip' ? key.ip : key.subject;
    const digest = await hmac(settings.quota, settings.target.sessionPrefix + key.kind + ':' + identity);
    const counters: { kind: string; digest: string; shard?: string }[] = [{ kind: key.kind, digest }];
    if (key.kind === 'login-ip') {
      const account = await hmac(settings.quota, settings.target.sessionPrefix + 'login-account-ip:' + key.email + ':' + key.ip);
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

async function valid(settings: Config) {
  const { target, apiKey, keyId, signing, session, quota, materialPin } = settings;
  // The custodian supplies this digest independently for the intended project.
  return await digest(apiKey) === target.keyPin
    && await digest(JSON.stringify([target.project, keyId, signing, session, quota])) === materialPin;
}

export async function configured(env: Settings, target: Target = certificationTarget) {
  const settings = config(env, target);
  return Boolean(settings && await valid(settings) && Date.now() < settings.expires);
}

type Auth = SupabaseClient['auth'];
type Current = () => boolean;

// Names and arguments come exclusively from the role and queue readers.
async function signedOperation(settings: Config, transport: Transport, auth: Auth,
  subject: string, current: Current, operation: typeof roleName | QueueOperation | 'admin_update_course', args: object = {}, proof?: (hash: string, token: string) => void) {
  if (!current()) return null;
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
  const write = operation === 'admin_update_course';
  const quota = await checkQuota(settings, { kind: write ? 'rpc-write' : 'rpc-read', subject });
  if (quota !== true || !current()) return null;

  // Recheck after waiting for write admission, before dispatching the single mutation.
  if (write && await signedOperation(settings, transport, auth, subject, current, roleName) !== 'admin') return null;
  const issued = String(Math.floor(Date.now() / 1000));
  const nonce = crypto.randomUUID();
  const endpoint = [settings.target.project, 'POST', 'admin_signed_rpc'];
  const actor = [subject, issued, nonce, settings.keyId];
  const payload = JSON.stringify(args);
  const [signature, payloadSignature] = await Promise.all([
    hmac(settings.signing, ['studiamatch-admin-rpc-v1', ...endpoint, ...actor].join('\n')),
    hmac(settings.signing, ['studiamatch-admin-rpc-payload-v1', ...endpoint,
      operation, ...actor, payload].join('\n')),
  ]);
  if (!current() || Date.now() >= settings.expires || session.expires_at * 1000 <= Date.now()) return null;
  const response = await transport(new Request(settings.endpoint + '/rest/v1/rpc/admin_signed_rpc', {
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
  const body: unknown = await response.json();
  if (proof && operation === roleName && (body === 'admin'||body==='user')) {
    proof(await digest(['studiamatch-admin-rpc-payload-v1', ...endpoint, operation, ...actor, payload].join('\n')), session.access_token);
  }
  return current() && Date.now() < settings.expires && Date.now() < session.expires_at * 1000 ? body : null;
}

function signedRole(settings: Config, transport: Transport,allowUser=false): SignedRolePort {
  return async ({ auth, subject, requestId, current }) => {
    const operation = roleName;
    const role = await signedOperation(settings, transport, auth, subject, current, operation);
    if ((role !== 'admin' && !(allowUser && role==='user')) || !current() || Date.now() >= settings.expires) return null;
    return { operation, subject, requestId, signature: 'verified',
      quota: { subject, status: 'consumed' }, role };
  };
}

function authClient(settings: Config, transport: Transport): Pick<SupabaseClient, 'auth'> {
  const auth = new AuthClient({
    url: settings.endpoint + '/auth/v1', headers: { apikey: settings.apiKey },
    storageKey: crypto.randomUUID(), persistSession: false, autoRefreshToken: false,
    detectSessionInUrl: false, debug: false,
    async fetch(input, init) {
      // Never forward external URLs or propagate transport exceptions to SDK diagnostics.
      try {
        const request = new Request(input, { ...init, redirect: 'error', cache: 'no-store' });
        const url = new URL(request.url);
        const route = request.method + ' ' + url.pathname + url.search;
        if (url.origin === settings.endpoint && !url.username && !url.password && !url.hash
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

// Volatile claims and MFA only. The direct owner supplies a durable first form and SQLite sessions.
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
type FirstForm = {
  save(binding: string, expires: number, previous: string | null): Promise<void>;
  take(binding: string): number | null;
  flush(): Promise<void>;
  claimed(binding: string, expires: number): void;
  finishClaim(success: boolean): void;
};
type Editorial = {
  send?: (ticket:string,address:string)=>Promise<boolean>;
  directory?: (refresh:boolean)=>Promise<object>;
  catalog?: (provider:string,key?:string)=>Promise<object[]>;
  ttl?:number;
  deadline?: (ttl:number)=>Promise<{authority:string;expires:number}>;
  decisions?: DecisionPort;
  command?: (body: string, signature: string, context: {token:string;subject:string;session:string}) => Promise<unknown>;
  privateDetail: (display: unknown, controls: string) => Response | Promise<Response>;
  pendingContacts?: (project: string, subject: string) => Promise<unknown>;
};
export function createCertificationAccess(env: Settings, injected?: Transport, owner?: Owner,
  target: Target = certificationTarget, firstForm?: FirstForm, editorial?: Editorial) {
  const transport: Transport = injected ?? (request => fetch(request));
  const proPort=env.ADMIN_PRO_FLOWS as Pick<Editorial,'command'>|undefined;
  const flowsOnly=!!owner && target.project===productionTarget.project && target.origin===productionTarget.origin
    && typeof proPort?.command==='function';
  const editor = flowsOnly ? {
    command:proPort!.command!.bind(proPort),privateDetail:()=>new Response(null,{status:403})
  } as Editorial : owner && target.origin === certificationTarget.origin && target.project === certificationTarget.project
    && typeof injected === 'function' ? editorial : undefined;
  const settings = config(env, target);
  if (!settings || typeof transport !== 'function') {
    return async (_request: Request) => new Response(null, { status: 503, headers: { 'Cache-Control': 'no-store' } });
  }
  const adapter = supabaseAdapter(() => authClient(settings, transport), signedRole(settings, transport,!!editor?.command),
    editor ? async (auth, subject, current, request: QueueRequest,memberRole) => {
      if(flowsOnly && (memberRole!=='admin'||(request.form &&
        !/^control:(?:run:FG[123]|edit:FG[123]|schedule|back|open)$/.test(request.form.get('move')??''))))return null;
      const execute = async (operation: string, args: object, write = false) => {
        if (!editor.command || !current()) return null;
        if(flowsOnly && !(operation==='identity' || (operation==='manage' && (args as {action?:string}).action==='overview')
          || (operation==='settings' && write && ['run','schedule'].includes((args as {action:string}).action))))return null;
        if (write && await checkQuota(settings,{kind:'rpc-write',subject}) !== true) return null;
        let roleProof: string | undefined, verifiedToken: string | undefined;
        const role = await signedOperation(settings, transport, auth, subject, current, roleName, {},
          (hash, token) => { roleProof = hash; verifiedToken = token; });
        if (role!==memberRole || (role==='user' && (['contacts','manage','settings','quality'].includes(operation)
          || (operation==='decision' && ((args as {inspect?:string}).inspect==='withdraw'
            || (args as {confirm?:{action?:string}}).confirm?.action==='withdraw')))) || !roleProof || !verifiedToken || !current()) return null;
        const part = verifiedToken.split('.')[1].replaceAll('-', '+').replaceAll('_', '/');
        const session = JSON.parse(atob(part)).session_id;
        if (typeof session !== 'string' || !subjectId.test(session)) return null;
        const body = JSON.stringify({project:target.project, actor:subject, keyId:settings.keyId,
          id:crypto.randomUUID(), roleProof, sessionProof:await digest(session), operation, args});
        const signature = await hmac(settings.signing,'studiamatch-panel-v1\n'+body);
        if (!current() || Date.now() >= settings.expires) return null;
        const data = await editor.command(body,signature,{token:verifiedToken,subject,session});
        return current() && Date.now() < settings.expires ? data : null;
      };
      const own = editor.command ? await execute('identity',{}) as {alias?:unknown}|null : null;
      if(editor.command && typeof own?.alias!=='string') return null;
      if(flowsOnly){
        const page=await controlPage({...request,form:request.form??new URLSearchParams({move:'control:open'})},execute,{},digest);
        if(!current())return null;
        return {...page,view:{...page.view,memberRole,flowsOnly:true,workName:own?.alias}};
      }
      if(memberRole==='user'&&request.form?.get('move')==='capture-withdraw')return null;
      const control=request.form?.get('move')?.startsWith('control:');
      if(control && (!editor.command || memberRole!=='admin')) return null;
      if ((request.form?.get('move')?.startsWith('control:catalog:') || request.form?.get('move')==='control:directory') &&
        (await checkQuota(settings,{kind:'rpc-write',subject}) !== true || !current())) return null;
      const result = control ? await controlPage(request,execute,editor,digest) : editor.command ? await readQueue(
        async (op,args) => panelResult(op,args,await execute(op,args)),request,
        async args => panelResult('admin_update_course',args,await execute('admin_update_course',args,true)),
        command => execute('decision',command,'confirm' in command),
      ) : await readQueue((operation, args) => signedOperation(settings, transport, auth, subject, current, operation, args),
        // Adaptador local anterior. Ninguna petición puede elegir el puerto.
        request, args => signedOperation(settings, transport, auth, subject, current, 'admin_update_course', args),
        // A course-only RPC cannot check edition and revision atomically.
        // No deployed handler supplies this private transaction port.
        async command => {
          const kind = 'confirm' in command ? 'rpc-write' : 'rpc-read';
          if (!current() || await checkQuota(settings, { kind, subject }) !== true || !current()) return null;
          if (await signedOperation(settings, transport, auth, subject, current, roleName) !== 'admin'
              || !current() || Date.now() >= settings.expires) return null;
          const result = await editor.decisions!(target.project, subject, command);
          return current() && Date.now() < settings.expires ? result : null;
        });
      if(editor.command && result){
        const check=await auth.getUser();
        if(check.error || check.data.user?.id!==subject || !check.data.user.email || !current())return null;
        const view={...result.view,memberRole,workName:own?.alias,email:check.data.user.email};
        if(memberRole==='user') return {...result,view};
        Object.assign(result.view,view);
      }
      // Only the initial panel read, never the state retained for the next form.
      const contacts = editor.command ? () => execute('contacts',{}) : editor.pendingContacts;
      if (!contacts || request.form || !result) return result;
      const authorize = async () =>
        await signedOperation(settings, transport, auth, subject, current, roleName) === 'admin' && current()
          ? { role: 'admin', aal: 'aal2', subject, session: auth } : null;
      const inbox = await informationQueue(authorize, () => contacts(target.project, subject));
      return { ...result, view: { ...result.view, inbox } };
    } : undefined,!!editor?.command);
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
    now: Date.now, expectedOrigin: target.origin, label: target.label,
    transaction: flowStore(), firstForm, privateDetail: editor?.privateDetail, provider: custody(settings.session), adapter,
    sessionPort: owner ? () => owner : adminSessionPort(settings.namespace),
  };
  return async (request: Request, context?: { waitUntil: (job: Promise<boolean>) => void }, trustedIp?: string, replacement = false) => {
    if (!await valid(settings)) {
      return new Response(null, { status: 503, headers: { 'Cache-Control': 'private, no-store' } });
    }
    const path = new URL(request.url).pathname;
    if (request.method === 'POST' && (path === '/access/login' || path === '/access/totp') && !(owner ? trustedIp : hasIngress(request))) {
      return new Response(null, { status: 503, headers: { 'Cache-Control': 'private, no-store' } });
    }
    const options = { ...ports, quota: admission(trustedIp), waitUntil: context?.waitUntil.bind(context) };
    return createAccess(options)(request, replacement);
  };
}

// Same private counter and fixed certification scope as the ordinary login.
export async function inviteQuota(env: Settings, target: Target, ip: string, subject?: string) {
  const settings = config(env, target);
  if (!settings || target.project !== certificationTarget.project || target.origin !== certificationTarget.origin
      || !await valid(settings) || Date.now() >= settings.expires) return new Response(null, { status: 503 });
  return checkQuota(settings, subject ? { kind: 'mfa', subject } : { kind: 'login-ip', ip, email: 'invite' });
}
