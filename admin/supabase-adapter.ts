import type { SupabaseClient } from '@supabase/supabase-js';

type Credentials = Parameters<SupabaseClient['auth']['signInWithPassword']>[0];
type Handle = { client: SupabaseClient; factorId: string; subject: string };

// Server-only port for the pinned SDK. The lab never constructs or configures a real client.
// Each invocation of newClient must provide an isolated server client without persistent storage.
export function supabaseAdapter(newClient: () => SupabaseClient) {
  async function close({ client }: Handle) {
    await client.auth.signOut({ scope: 'local' });
  }

  return {
    async open(credentials: Credentials) {
      const client = newClient();
      const login = await client.auth.signInWithPassword(credentials);
      if (login.error || !login.data.user || !login.data.session) return null;
      const user = await client.auth.getUser();
      const factors = await client.auth.mfa.listFactors();
      const totp = factors.data?.totp.filter(f => f.status === 'verified');
      if (user.error || user.data.user?.id !== login.data.user.id || factors.error || totp?.length !== 1) {
        await client.auth.signOut({ scope: 'local' });
        return null;
      }
      const subject = login.data.user.id;
      return { id: subject, totp: true, handle: { client, subject, factorId: totp[0].id } };
    },
    async confirmTotp(handle: Handle, code: string) {
      const { client, factorId } = handle;
      const challenge = await client.auth.mfa.challenge({ factorId });
      if (challenge.error || !challenge.data) return false;
      const response = await client.auth.mfa.verify({ factorId, challengeId: challenge.data.id, code });
      return !response.error && response.data?.user.id === handle.subject;
    },
    async verifyIdentity({ client, subject }: Handle) {
      const current = await client.auth.getUser();
      if (current.error || current.data.user?.id !== subject) return null;
      const level = await client.auth.mfa.getAuthenticatorAssuranceLevel();
      if (level.error || level.data?.currentLevel !== 'aal2') return null;
      const assurance = await client.rpc('admin_has_aal2');
      if (assurance.error || assurance.data !== true) return null;
      const membership = await client.rpc('admin_current_user_role');
      if (membership.error || !['admin', 'user'].includes(membership.data)) return null;
      return { id: subject, name: 'Cuenta verificada', aal: 'aal2', active: true, role: membership.data };
    },
    close,
  };
}
