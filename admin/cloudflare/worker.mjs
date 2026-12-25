const page = `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow, noarchive">
  <title>Acceso cerrado · Administración de StudiaMatch</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      min-height: 100svh;
      display: grid;
      place-items: center;
      padding: 1.25rem;
      font: 1rem/1.55 system-ui, sans-serif;
      background: #f2f6f8;
      color: #142e42;
    }
    main {
      width: min(100%, 34rem);
      padding: clamp(1.5rem, 6vw, 3rem);
      background: #fff;
      border: 1px solid #d7e4e8;
      border-radius: 1.25rem;
      box-shadow: 0 1rem 3rem #142e420a;
    }
    header {
      display: flex;
      align-items: baseline;
      flex-wrap: wrap;
      gap: .5rem 1rem;
      justify-content: space-between;
      padding-bottom: 1.25rem;
      border-bottom: 1px solid #d7e4e8;
    }
    strong { font-size: 1.125rem; letter-spacing: -.03em; }
    header span { color: #14665e; font-size: .875rem; font-weight: 600; }
    h1 {
      font-size: clamp(1.85rem, 6vw, 2.5rem);
      line-height: 1.12;
      letter-spacing: -.045em;
      margin: 1.75rem 0 .8rem;
    }
    p { color: #405868; margin: 0; max-width: 42ch; }
  </style>
</head>
<body>
  <main>
    <header>
      <strong>StudiaMatch</strong>
      <span>Entorno de certificación</span>
    </header>
    <h1>Acceso cerrado</h1>
    <p>El panel de administración estará disponible cuando finalicen las pruebas de seguridad.</p>
  </main>
</body>
</html>`;

const headers = {
  'Content-Type': 'text/html; charset=utf-8',
  'Cache-Control': 'no-store, max-age=0',
  'X-Robots-Tag': 'noindex, nofollow, noarchive',
  'Content-Security-Policy': "default-src 'none'; style-src 'sha256-vcPBRuPtCbYJGVbJMRBMYXT9mR2FUUMQRLiaSxg61PU='; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
};

export default {
  fetch(request) {
    return new Response(request.method === 'HEAD' ? null : page, { status: 503, headers });
  },
};
