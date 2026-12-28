import { style } from './access-forms.mjs';

export const privateHeaders = {
  'Cache-Control': 'private, no-store',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
  'X-Robots-Tag': 'noindex, nofollow, noarchive',
  'Cross-Origin-Resource-Policy': 'same-origin',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'X-Frame-Options': 'DENY',
};

const clearFragment = "history.replaceState(null, '', '/admin/login?alta=1');";
const watchNavigation = `
  window.addEventListener('hashchange', reopen);
  window.addEventListener('popstate', reopen);
`;
const closedScript = `(() => {
  function reopen() { ${clearFragment} }
  reopen();
  ${watchNavigation}
})();`;
const script = `(() => {
  const recover = location.search==='?recuperar=1';
  let fragment = location.hash;
  ${clearFragment}
  let token = '';
  if (/^#(?:type=invite&token_hash=[A-Za-z0-9_-]{32,128}|token_hash=[A-Za-z0-9_-]{32,128}&type=invite)$/.test(fragment)) {
    token = new URLSearchParams(fragment.slice(1)).get('token_hash');
  }
  fragment = '';
  let stopped = false;
  let ticket = '';
  let step = 'invite';
  let busy = false;
  const byId = id => document.getElementById(id);
  const abort = new AbortController();
  function end(title, message) {
    stopped = true;
    token = ticket = '';
    abort.abort();
    const form = byId('setup');
    if (form) {
      form.reset();
      byId('qr').width = 0;
      form.remove();
    }
    if (byId('title')) {
      byId('title').textContent = title;
      byId('message').textContent = message;
      byId('title').focus();
    }
  }
  // A second link or history entry never supplies a new credential here.
  function reopen() {
    if (location.hash) { ${clearFragment} }
    end('Enlace reabierto', step === 'done'
      ? 'Authenticator ya se confirmó. Para otra invitación, abre su enlace en una pestaña nueva.'
      : 'Por seguridad, cerramos este formulario. Abre el enlace original en una pestaña nueva. Si ya lo aceptaste, consulta al responsable antes de continuar.');
  }
  ${watchNavigation}
  const failed = () => end('No se pudo confirmar el alta', 'No repitas el envío. Pide al responsable que compruebe el estado antes de solicitar otra invitación.');
  window.addEventListener('pagehide', () => { if (!stopped) failed(); });
  window.addEventListener('DOMContentLoaded', () => {
    if (stopped || location.hash) return reopen();
    if (!token) return end('Enlace incompleto', 'Abre el enlace original desde tu correo de invitación.');
    const form = byId('setup');
    const action = byId('action');
    const notice = byId('notice');
    const password = byId('password');
    const repeat = byId('repeat');
    const code = byId('code');
    form.hidden = false;
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!event.isTrusted || busy || stopped || document.hidden) return;
      if (location.hash) return reopen();
      notice.textContent = '';
      if (step === 'password' && password.value !== repeat.value) {
        notice.textContent = 'Las contraseñas no coinciden. Revisa la confirmación.';
        repeat.focus();
        return;
      }
      busy = action.disabled = true;
      const body = JSON.stringify(step === 'invite' ? {step, token_hash: token} :
        step === 'password' ? {step, ticket, password: password.value} : {step, ticket, code: code.value});
      token = ticket = password.value = repeat.value = code.value = '';
      if (step === 'invite') setTimeout(() => { if (!stopped) failed(); }, 300000);
      try {
        const response = await fetch('/admin/login?alta=1', {
          method: 'POST', mode: 'same-origin', credentials: 'omit', cache: 'no-store', redirect: 'error',
          referrerPolicy: 'strict-origin', headers: {'Content-Type':'application/json'}, body, signal: abort.signal,
        });
        if (stopped) return;
        if (response.status === 429) return end('Límite de intentos', 'Espera y pide al responsable que revise el estado de tu invitación.');
        if (response.status === 403 && step === 'invite') return end('Invitación no válida', 'El enlace puede haber vencido o haberse usado. Solicita una revisión de tu invitación.');
        if (response.status !== 200 || response.redirected || response.url !== location.origin + '/admin/login?alta=1') return failed();
        const next = await response.json();
        if (stopped) return;
        if (recover && step==='password' && next.step==='done') {
          step='done';
          return end('Contraseña actualizada','Cierra esta página. Vuelve a iniciar sesión con tu contraseña y Authenticator.');
        }
        if (!recover && step === 'totp' && next.step === 'done') {
          step = 'done';
          return end('Authenticator confirmado', 'Tu cuenta está habilitada. Inicia sesión con tu correo, contraseña y Authenticator.');
        }
        if (!/^[a-f0-9]{32}[.][a-f0-9]{64}$/.test(next.ticket)) return failed();
        ticket = next.ticket;
        if (next.retry && step === next.step && step !== 'invite') {
          notice.textContent = step === 'password' ? 'Elige otra contraseña más segura.' : 'Código incorrecto. Usa el siguiente código de Authenticator.';
        } else if (recover && step==='invite' && next.step==='totp') {
          step='totp';
          byId('title').textContent='Confirma tu identidad';
          byId('message').textContent='Introduce el código de tu Authenticator actual.';
          byId('qr').hidden=true;
          byId('factor').hidden=byId('factor').disabled=false;
          action.textContent='Comprobar código';
        } else if (step === (recover?'totp':'invite') && next.step === 'password') {
          byId('factor').hidden=byId('factor').disabled=true;
          step = 'password';
          byId('title').textContent = 'Crea tu contraseña';
          byId('message').textContent = 'Usa al menos 12 caracteres y una contraseña exclusiva para esta cuenta.';
          byId('credentials').hidden = byId('credentials').disabled = false;
          action.textContent = recover?'Guardar contraseña':'Guardar y configurar Authenticator';
        } else if (!recover && step === 'password' && next.step === 'totp') {
          step = 'totp';
          byId('credentials').disabled = byId('credentials').hidden = true;
          byId('title').textContent = 'Vincula Authenticator';
          byId('message').textContent = 'Escanea el QR desde tu aplicación y escribe el código de seis dígitos. No compartas esta imagen.';
          if (next.qr.length !== 37 || !next.qr.every(row => /^[01]{37}$/.test(row))) return failed();
          const ctx = byId('qr').getContext('2d');
          ctx.fillStyle = 'white';
          ctx.fillRect(0, 0, 270, 270);
          ctx.fillStyle = 'black';
          next.qr.forEach((row,y) => [...row].forEach((bit,x) => {
            if (bit === '1') ctx.fillRect((4+x)*6, (4+y)*6, 6, 6);
          }));
          byId('factor').hidden = byId('factor').disabled = false;
          action.textContent = 'Confirmar código';
        } else return failed();
        busy = action.disabled = false;
        (step === 'password' ? password : code).focus();
      } catch { if (!stopped) failed(); }
    });
  }, {once:true});
})();`;

const css = style + `
  [hidden] { display:none!important }
  fieldset { border:0; padding:0; margin:0; min-width:0 }
  canvas { display:block; width:min(100%,270px); height:auto; margin:auto; image-rendering:pixelated }
  #notice { color:#9a241a; margin:1rem 0 0; font-weight:600 }
  button:disabled { opacity:.7; cursor:wait }
`;
async function hash(text) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return "'sha256-" + btoa(String.fromCharCode(...new Uint8Array(bytes))) + "'";
}

export async function invitationPage(enabled,recovery=false) {
  const raw = enabled ? script : closedScript;
  const js = recovery ? raw.replaceAll('?alta=1','?recuperar=1').replaceAll('type=invite','type=recovery')
    .replaceAll('invitación','solicitud de recuperación').replaceAll('Invitación','Recuperación')
    .replace('el alta','el cambio') : raw;
  const policy = "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; " +
    "connect-src 'self'; script-src " + await hash(js) + "; style-src " + await hash(css);
  const content = enabled ? `<h1 tabindex="-1" id="title">${recovery?'Recupera tu contraseña':'Acepta tu invitación'}</h1>
  <p id="message">Continúa solo si esperabas ${recovery?'este enlace de recuperación':'esta invitación'} de StudiaMatch. El enlace es de un solo uso. Ten Authenticator a mano para terminar en cinco minutos.</p>
  <noscript>Necesitas JavaScript para aceptar la invitación.</noscript>
  <form id="setup" hidden autocomplete="off">
    <fieldset id="credentials" disabled hidden>
      <label>Contraseña nueva<input id="password" type="password" autocomplete="new-password" minlength="12" maxlength="128" required></label>
      <label>Confirma la contraseña<input id="repeat" type="password" autocomplete="new-password" minlength="12" maxlength="128" required></label>
    </fieldset>
    <fieldset id="factor" disabled hidden>
      <canvas id="qr" width="270" height="270" role="img" aria-label="Código QR privado para vincular Authenticator"></canvas>
      <label>Código de Authenticator<input id="code" type="text" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" required></label>
    </fieldset>
    <p role="alert" id="notice"></p>
    <button type="submit" id="action">${recovery?'Comprobar enlace':'Aceptar invitación'}</button>
  </form>` : '<h1>Alta no disponible</h1><p>Conserva el correo y consulta al responsable antes de continuar.</p>';
  return new Response(`<!doctype html><html lang="es"><head><meta charset="utf-8"><script>${js}</script>
  <meta name="viewport" content="width=device-width,initial-scale=1"><title>Invitación · StudiaMatch</title>
  <style>${css}</style></head><body><main><header><div class="brand"><span class="mark">SM</span>StudiaMatch</div>
  <span class="environment">Certificación</span></header>${content}</main></body></html>`, {
    status: enabled ? 200 : 503,
    headers: { ...privateHeaders, 'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': policy },
  });
}
