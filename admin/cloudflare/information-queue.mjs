// Vista privada, sin ruta propia. Inyectar únicamente dentro de la lectura autorizada del panel.
export async function informationQueue(authorize, readPending) {
  const initial = await authorize();
  if (!initial || initial.aal !== 'aal2' || initial.role !== 'admin' || !initial.subject || !initial.session) throw Error('Acceso');
  const rows = await readPending(initial);
  if (!Array.isArray(rows) || rows.length>20) throw Error('Cola');
  const items = rows.map(({course,email}) => {
    if (typeof course !== 'string' || !course || typeof email !== 'string' || !email.includes('@')) throw Error('Contacto');
    const escape = s => s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    return '<li>'+escape(course)+' · '+escape(email)+'</li>';
  });
  const current = await authorize();
  if (!current || current.aal !== 'aal2' || current.role !== 'admin' ||
      current.subject !== initial.subject || current.session !== initial.session) throw Error('Acceso');
  return '<section><h2>Solicitudes de información pendientes</h2><ol>'+items.join('')+'</ol></section>';
}
