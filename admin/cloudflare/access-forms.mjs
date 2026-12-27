const style = `
  :root {
    color-scheme: light;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
    color: #16213b;
    background: #f5f7fc;
    line-height: 1.5;
    -webkit-text-size-adjust: 100%;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    min-height: 100dvh;
    display: grid;
    place-items: center;
    padding: clamp(1rem, 4vw, 2rem);
    background: radial-gradient(ellipse at 12% 0%, #e5e9ff, transparent 62%),
                radial-gradient(ellipse at 95% 95%, #e1efff, transparent 55%);
  }
  main {
    width: min(100%, 26rem);
    min-width: 0;
    padding: clamp(1.25rem, 6vw, 2.25rem);
    background: white;
    border: 1px solid #dbe2f0;
    border-radius: 1.25rem;
    box-shadow: 0 1rem 3rem #2b3c7312, 0 .25rem .75rem #2b3c7308;
    overflow-wrap: anywhere;
  }
  header, .brand, .steps { display: flex; align-items: center; }
  header { justify-content: space-between; flex-wrap: wrap; gap: .75rem; }
  .brand { gap: .6rem; font-size: 1.15rem; font-weight: 780; letter-spacing: -.04em; }
  .mark {
    display: grid; place-items: center;
    width: 2.25rem; height: 2.25rem;
    background: #353bc0; color: white;
    border-radius: .7rem; letter-spacing: -.035em; font-size: .94rem;
  }
  .environment { font-size: .8rem; color: #535f77; font-weight: 500; }
  .steps { margin-top: 2rem; gap: .75rem; color: #3640ab; font-size: .875rem; font-weight: 650; }
  .progress { display: flex; flex: 1; gap: .35rem; }
  .progress span { height: .28rem; flex: 1; border-radius: 1rem; background: #e4e8f5; }
  .progress span:first-child, .progress.complete span { background: #4048c4; }
  h1 { margin: 1rem 0 .5rem; font-size: clamp(1.55rem, 5.3vw, 1.9rem); line-height: 1.22; letter-spacing: -.04em; }
  header + h1 { margin-top: 2rem; }
  p { margin: 0 0 1.5rem; color: #505c74; font-size: .98rem; }
  label { display: block; color: #222c43; font-weight: 600; font-size: .93rem; margin-top: 1rem; }
  input, button {
    display: block; width: 100%; min-width: 0; min-height: 3rem; padding: .7rem .85rem;
    font: inherit; font-size: 1rem; border-radius: .65rem;
  }
  input { margin-top: .4rem; color: #16213b; background: #fff; border: 1px solid #8793ac; font-weight: 400; }
  input[inputmode="numeric"] {
    text-align: center; font-size: 1.45rem; font-weight: 650;
    font-variant-numeric: tabular-nums; letter-spacing: .24em;
  }
  button {
    margin-top: 1.5rem; border: none; background: #343cbb; color: #fff;
    font-weight: 650; cursor: pointer;
  }
  button:hover { background: #282f99; }
  a { display: block; margin-top: 1rem; padding: .55rem; text-align: center; font-weight: 600;
    color: #333aa2; text-underline-offset: .2em; }
  :focus-visible { outline: 3px solid #215ccb; outline-offset: 3px; }
  section p { margin: .6rem 0; }
  @media (max-width: 23rem) {
    header { gap: .5rem; }
    .steps { margin-top: 1.5rem; }
    input[inputmode="numeric"] { letter-spacing: .14em; }
  }
  @media (forced-colors: active) {
    .progress span { border: 1px solid CanvasText; }
    .progress span:first-child, .progress.complete span { background: CanvasText; }
    button { border: 1px solid ButtonText; }
  }
`;

const forms = {
  login: {
    step: 1,
    title: 'Inicia sesión',
    description: 'Usa tu correo y contraseña de StudiaMatch. El formulario vence en 5 minutos. Si vence, vuelve al inicio.',
    fields: `<label>Correo electrónico
      <input name="email" type="email" autocomplete="username" maxlength="254" required>
    </label>
    <label>Contraseña
      <input name="password" type="password" autocomplete="current-password" required>
    </label>`,
    button: 'Continuar',
  },
  totp: {
    step: 2,
    title: 'Verifica tu acceso',
    description: 'Introduce el código de 6 dígitos de tu aplicación Authenticator.',
    fields: `<label>Código de verificación
      <input name="code" type="text" inputmode="numeric" autocomplete="one-time-code"
        pattern="[0-9]{6}" maxlength="6" required>
    </label>`,
    button: 'Verificar código',
  },
  logout: { title: 'Panel de administración', button: 'Cerrar sesión' },
};

const back = '<a href="/admin/login">Volver al inicio</a>';

function render(title, label, content, status = 200) {
  const page = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>${title} · StudiaMatch</title>
  <style>${style}</style>
</head>
<body>
  <main>
    <header>
      <strong class="brand"><span class="mark" aria-hidden="true">SM</span>StudiaMatch</strong>
      <span class="environment">${label}</span>
    </header>
    ${content}
  </main>
</body>
</html>`;
  return new Response(page, { status, headers: {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store, private',
    'Content-Security-Policy': "default-src 'none'; style-src 'sha256-pfGAtqV0uR3nq1BshmEwnWg1aniXbcSXJKn9+sinFhY='; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    'X-Robots-Tag': 'noindex, nofollow',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'same-origin',
  } });
}

export function formPage(action, csrf, role, label, deadline) {
  const form = forms[action];
  const steps = form.step ? `<div class="steps">
      <span>Paso ${form.step} de 2</span>
      <div class="progress${form.step === 2 ? ' complete' : ''}" aria-hidden="true"><span></span><span></span></div>
    </div>` : '';
  const content = action === 'logout'
    ? `<section aria-label="Identidad activa">
        <p>Sesión verificada en el servidor</p>
        <p>Rol activo · ${role === 'admin' ? 'Administrador' : 'Usuario'}</p>
      </section>`
    : `<p>${form.description}</p>${form.fields}`;
  return render(form.title, label, `${steps}
    <h1>${form.title}</h1>
    <form method="post" action="/access/${action}">
      <input type="hidden" name="csrf" value="${csrf}">
      ${deadline ? `<input type="hidden" name="deadline" value="${deadline}">` : ''}
      ${content}
      <button type="submit">${form.button}</button>
    </form>
    ${action === 'logout' ? '' : back}`);
}

export function expiredFlow(label) {
  const title = 'Reinicia el acceso';
  return render(title, label, `<h1>${title}</h1>
    <p role="alert">Este formulario ya no está disponible. Vuelve al inicio para abrir uno nuevo.</p>
    ${back}`, 403);
}

export function accessError(response, label) {
  const title = 'No pudimos verificar tu acceso';
  const page = render(title, label, `<h1>${title}</h1>
    <p role="alert">Vuelve al inicio para intentarlo de nuevo.</p>
    ${back}`, response.status);
  const retry = response.headers.get('Retry-After');
  if (retry !== null) page.headers.set('Retry-After', retry);
  return page;
}
