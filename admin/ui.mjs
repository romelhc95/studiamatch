import { controller, request } from './client.mjs';

const get = id => document.getElementById(id);
const channel = new BroadcastChannel('studiamatch-admin-lab');
const messages = {
  checking: 'Comprobando sesión…',
  guest: 'Sesión cerrada.',
  totp: 'Confirma el segundo factor de prueba.',
  active: 'Sesión verificada en el servidor · AAL2',
  denied: 'Acceso denegado.',
  stale: 'La sesión cambió. Vuelve a comprobarla.',
};

function render(state) {
  const active = state.phase === 'active';
  get('name').textContent = active ? state.name : '';
  get('role').textContent = active ? (state.role === 'admin' ? 'Admin' : 'Editor') : '';
  get('account').hidden = !active;
  get('choices').hidden = !['guest', 'active', 'denied'].includes(state.phase);
  get('factor').hidden = state.phase !== 'totp';
  get('status').textContent = state.error ? 'Acceso denegado. ' + messages[state.phase] : messages[state.phase];
}

const access = controller({ request, render, broadcast: event => channel.postMessage(event) });
channel.onmessage = event => access.receive(event.data);
for (const button of document.querySelectorAll('[data-account]')) {
  button.addEventListener('click', () => access.login(button.dataset.account));
}
get('confirm').addEventListener('click', () => access.confirm(true));
get('reject').addEventListener('click', () => access.confirm(false));
get('cancel').addEventListener('click', access.logout);
get('logout').addEventListener('click', access.logout);
window.addEventListener('pagehide', access.invalidate);
window.addEventListener('pageshow', event => { if (event.persisted) access.refresh(); });
document.addEventListener('visibilitychange', () => {
  if (document.hidden) access.invalidate();
  else access.refresh();
});
access.refresh();
