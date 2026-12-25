const style = `
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 1rem;
    background: #f2f6f8; color: #142e42; font: 1rem/1.5 system-ui, sans-serif; }
  main { width: min(100%, 28rem); padding: clamp(1.5rem, 6vw, 2.5rem); background: white;
    border-radius: 1rem; border: 1px solid #d7e4e8; }
  header { display: flex; justify-content: space-between; flex-wrap: wrap; gap: .5rem; }
  span { color: #14665e; font-size: .9rem; }
  h1 { font-size: 1.7rem; line-height: 1.2; margin: 1.8rem 0 1.2rem; }
  label { display: block; margin: 1rem 0; font-weight: 600; }
  input, button { width: 100%; padding: .8rem; border-radius: .5rem; font: inherit; }
  input { border: 1px solid #82929e; margin-top: .35rem; }
  button { background: #174e91; color: #fff; border: 0; cursor: pointer; margin-top: .75rem; }
  :focus-visible { outline: 3px solid #b35812; outline-offset: 3px; }
`;

const forms = {
  login: {
    title: 'Acceso de administración',
    fields: `<label>Correo electrónico
      <input name="email" type="email" autocomplete="username" maxlength="254" required>
    </label>
    <label>Contraseña
      <input name="password" type="password" autocomplete="current-password" required>
    </label>`,
    button: 'Continuar',
  },
  totp: {
    title: 'Verificación en dos pasos',
    fields: `<label>Código de tu aplicación de autenticación
      <input name="code" type="text" inputmode="numeric" autocomplete="one-time-code"
        pattern="[0-9]{6}" maxlength="6" required>
    </label>`,
    button: 'Verificar código',
  },
  logout: { title: 'Sesión verificada', button: 'Cerrar sesión' },
};

export function formPage(action, csrf, role) {
  const form = forms[action];
  const content = action === 'logout'
    ? '<p>Rol activo · ' + (role === 'admin' ? 'Administrador' : 'Editor') + '</p>'
    : form.fields;
  const page = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>${form.title} · StudiaMatch</title>
  <style>${style}</style>
</head>
<body>
  <main>
    <header><strong>StudiaMatch</strong><span>Entorno de certificación</span></header>
    <h1>${form.title}</h1>
    <form method="post" action="/access/${action}">
      <input type="hidden" name="csrf" value="${csrf}">
      ${content}
      <button type="submit">${form.button}</button>
    </form>
  </main>
</body>
</html>`;
  return new Response(page, { headers: {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'no-store, private',
    'Content-Security-Policy': "default-src 'none'; style-src 'sha256-Smr0xWA51b71VxHCPz+Zf2vviYk0dld8T1oX+9PH0q4='; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    'X-Robots-Tag': 'noindex, nofollow',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
  } });
}
