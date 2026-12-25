// No credentials, tokens or TOTP seeds are involved in the local adapter.
const accounts = new Map([
  ['a', { id: 'a', name: 'Cuenta A', role: 'user', active: true, totp: true }],
  ['b', { id: 'b', name: 'Cuenta B', role: 'admin', active: true, totp: true }],
  ['c', { id: 'c', name: 'Cuenta C', role: 'user', active: true, totp: true }],
  ['inactive', { id: 'inactive', name: 'Inactiva', role: 'admin', active: false, totp: true }],
  ['outside', { id: 'outside', name: 'Sin membresía', role: null, active: false, totp: true }],
  ['missing', { id: 'missing', name: 'Sin segundo factor', role: 'admin', active: true, totp: false }],
]);

export function createFixture() {
  return {
    async open(account) {
      const user = accounts.get(account);
      if (!user?.totp) return null;
      return { id: user.id, totp: true, handle: { ...user, aal: 'aal1', closed: false } };
    },
    async confirmTotp(handle, accepted) {
      if (!handle.totp || handle.closed || !accepted || handle.aal !== 'aal1') return false;
      handle.aal = 'aal2';
      return true;
    },
    async verifyIdentity(handle) {
      return handle.closed ? null : { ...handle };
    },
    async close(handle) {
      handle.closed = true;
    },
  };
}
