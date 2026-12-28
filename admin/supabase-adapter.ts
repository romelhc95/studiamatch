import type { SupabaseClient } from '@supabase/supabase-js';

if (typeof window !== 'undefined' || typeof document !== 'undefined' || !('process' in globalThis)) {
  throw new Error('El adaptador de acceso solo se admite en el servidor.');
}

type AuthOnly = Pick<SupabaseClient, 'auth'>;
type Credentials = Parameters<SupabaseClient['auth']['signInWithPassword']>[0];
type RoleRequest = Readonly<{
  operation: 'admin_current_user_role';
  auth: SupabaseClient['auth'];
  subject: string;
  requestId: symbol;
  current: Current;
}>;

// The server port owns signing, transport and the per-user quota. Only a verified
// result for this request may be returned. No credentials or tokens cross this interface.
export type SignedRolePort = (request: RoleRequest) => Promise<Readonly<{
  operation: 'admin_current_user_role';
  subject: string;
  requestId: symbol;
  signature: 'verified';
  quota: { subject: string; status: 'consumed' };
  role: 'admin' | 'user';
}> | null>;

const sessionKey = Symbol('admin');
type Handle = Readonly<{ [sessionKey]: true }>;
type Session = {
  client: AuthOnly;
  subject: string;
  factorId: string;
  phase: 'pending' | 'admitting' | 'admitted' | 'denied' | 'confirming' | 'active';
  revision: number;
};
type Current = () => boolean;

// A client and its Auth instance belong to one session, even across adapter factories.
const used = new WeakSet<object>();

async function signOut(client: AuthOnly) {
  try {
    const result = await client.auth.signOut({ scope: 'local' });
    return result?.error === null;
  } catch {
    return false;
  }
}

async function sameUser(client: AuthOnly, subject: string) {
  const result = await client.auth.getUser();
  return result?.error === null && result.data?.user?.id === subject;
}

async function verifiedFactor(client: AuthOnly) {
  const factors = await client.auth.mfa.listFactors();
  const totp = factors?.data?.totp;
  if (factors?.error !== null || !Array.isArray(totp) || totp.length !== 1) return null;
  const factor = totp[0];
  if (factor?.factor_type !== 'totp' || factor.status !== 'verified') return null;
  return typeof factor.id === 'string' && factor.id.trim() ? factor.id : null;
}

async function readIdentity(session: Session, current: Current, signedRole: SignedRolePort) {
  const { client, subject, factorId } = session;
  if (!await sameUser(client, subject) || !current()) return null;
  if (await verifiedFactor(client) !== factorId || !current()) return null;
  const level = await client.auth.mfa.getAuthenticatorAssuranceLevel();
  if (!current() || level?.error !== null || level.data?.currentLevel !== 'aal2') return null;
  const request: RoleRequest = Object.freeze({
    operation: 'admin_current_user_role', auth: client.auth, subject, requestId: Symbol(), current,
  });
  const membership = await signedRole(request);
  if (!current() || !membership || membership.operation !== request.operation
      || membership.requestId !== request.requestId || membership.subject !== subject
      || membership.signature !== 'verified' || membership.quota?.subject !== subject
      || membership.quota.status !== 'consumed') return null;
  // Free returns these roles only for active members with account_status = 'ready'.
  const role = membership.role;
  if (role !== 'admin' && role !== 'user') return null;
  if (!await sameUser(client, subject) || !current()) return null;
  return { id: subject, name: 'Cuenta verificada', aal: 'aal2', active: true, role } as const;
}

// Inactive until the signed gateway and quota are verified. The caller must supply
// a fresh, server-only client with no persistent session, auto-refresh or URL detection.
export function supabaseAdapter<Navigation = undefined>(newClient: () => AuthOnly, signedRole: SignedRolePort,
  pendingReview?: (auth: AuthOnly['auth'], subject: string, current: Current, request: Navigation, role:'admin'|'user') => Promise<unknown>, allowUser=false) {
  const sessions = new WeakMap<Handle, Session>();

  async function close(handle: Handle) {
    const session = sessions.get(handle);
    if (!session) return false;
    sessions.delete(handle);
    return signOut(session.client);
  }

  async function open(credentials: Credentials) {
    if (typeof signedRole !== 'function') return null;
    let client: AuthOnly;
    try {
      client = newClient();
      if (!client?.auth || used.has(client) || used.has(client.auth)) return null;
      used.add(client);
      used.add(client.auth);
    } catch {
      return null;
    }
    try {
      const login = await client.auth.signInWithPassword(credentials);
      const subject = login?.data?.user?.id;
      if (login?.error === null && typeof subject === 'string' && subject.trim()
          && login.data.session?.user?.id === subject && await sameUser(client, subject)) {
        const factorId = await verifiedFactor(client);
        if (factorId) {
          const handle: Handle = Object.freeze({ [sessionKey]: true });
          sessions.set(handle, { client, subject, factorId, phase: 'pending', revision: 0 });
          return { id: subject, totp: true, handle } as const;
        }
      }
    } catch {
      // A rejected SDK call may already have created a session.
    }
    await signOut(client);
    return null;
  }

  async function admitTotp(
    handle: Handle,
    authorize: (subject: string) => Promise<true | Response>,
    matches: (subject: string) => Promise<boolean>,
  ) {
    const session = sessions.get(handle);
    if (!session || session.phase !== 'pending') throw new Error('Reto inválido');
    const { subject, revision } = session;
    session.phase = 'admitting';
    const current = () => sessions.get(handle) === session && session.phase === 'admitting'
      && session.subject === subject && session.revision === revision;
    try {
      const result = await authorize(subject);
      if (result !== true) return result;
      if (!current() || await matches(subject) !== true || !current()) throw new Error('Reto vencido');
      session.phase = 'admitted';
      return true;
    } finally {
      // A denied handle can only be closed. The caller owns the single sign-out.
      if (session.phase === 'admitting') session.phase = 'denied';
    }
  }

  async function confirmTotp(handle: Handle, code: string) {
    const session = sessions.get(handle);
    if (!session || (session.phase !== 'pending' && session.phase !== 'admitted')) return false;
    session.phase = 'confirming';
    const { client, subject, factorId } = session;
    const current = () => sessions.get(handle) === session;
    try {
      if (typeof code === 'string' && code.trim() && await sameUser(client, subject) && current()
          && await verifiedFactor(client) === factorId && current()) {
        const challenge = await client.auth.mfa.challenge({ factorId });
        const id = challenge?.data?.id;
        if (current() && challenge?.error === null && challenge.data?.type === 'totp'
            && typeof id === 'string' && id.trim()) {
          const verified = await client.auth.mfa.verify({ factorId, challengeId: id, code });
          if (current() && verified?.error === null && verified.data?.user?.id === subject
              && await readIdentity(session, current, signedRole) && current()) {
            session.phase = 'active';
            return true;
          }
        }
      }
    } catch {
      // A failed or incomplete confirmation invalidates the whole attempt.
    }
    await close(handle);
    return false;
  }

  async function verifyIdentityResult(handle: Handle) {
    const session = sessions.get(handle);
    if (!session || session.phase !== 'active') return { status: 'denied' } as const;
    const revision = ++session.revision;
    const current = () => sessions.get(handle) === session && session.revision === revision;
    const identity = await readIdentity(session, current, signedRole).catch(() => null);
    if (sessions.get(handle) !== session) return { status: 'denied' } as const;
    if (session.revision !== revision) return { status: 'superseded' } as const;
    if (!identity) {
      await close(handle);
      return { status: 'denied' } as const;
    }
    // Only the owner can invoke this read, once, after matching the cookie binding.
    if (!pendingReview || (identity.role !== 'admin' && !allowUser)) return { status: 'verified', identity } as const;
    const admittedRole=identity.role;
    let used = false;
    async function readQueue(live: Current, request: Navigation) {
      const valid = () => current() && live();
      if (used || !valid() || !session || !pendingReview) return { status: 'stale' } as const;
      used = true;
      const queue = await pendingReview(session.client.auth, session.subject, valid, request,admittedRole).catch(() => null);
      if (!valid()) return { status: 'stale' } as const;
      const after = await readIdentity(session, valid, signedRole).catch(() => null);
      if (!valid()) return { status: 'stale' } as const;
      if (after?.role !== admittedRole || after.id !== session.subject) return { status: 'denied' } as const;
      return { status: 'checked', queue } as const;
    }
    return { status: 'verified', identity, readQueue } as const;
  }

  async function verifyIdentity(handle: Handle) {
    const result = await verifyIdentityResult(handle);
    return result.status === 'verified' ? result.identity : null;
  }

  return { open, admitTotp, confirmTotp, verifyIdentity, verifyIdentityResult, close };
}
