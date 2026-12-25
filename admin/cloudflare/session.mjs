// Local server component. Its caller owns origin and CSRF checks before mutations.
// No Worker entry point, client, transport or Durable Object binding is created here.
const cookieName = '__Host-sm-admin';
const lifetime = 30 * 60 * 1000;
const headers = {
  'Cache-Control': 'no-store, private',
  'Vary': 'Cookie',
  'X-Content-Type-Options': 'nosniff',
};

function reply(status, data = null, cookie) {
  const response = new Response(data && JSON.stringify(data), { status, headers });
  if (data) response.headers.set('Content-Type', 'application/json; charset=utf-8');
  if (cookie !== undefined) {
    response.headers.set('Set-Cookie', cookieName + '=' + cookie +
      '; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=' + (cookie ? lifetime / 1000 : 0));
  }
  return response;
}

function readCookie(header) {
  if (typeof header !== 'string') return null;
  const matches = header.split(';').map(part => part.trim())
    .filter(part => part.startsWith(cookieName + '='));
  if (matches.length !== 1) return null;
  const value = matches[0].slice(cookieName.length + 1);
  return /^[0-9a-f]{64}$/.test(value) ? value : null;
}

const hex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');

async function digest(value) {
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
  return hex(new Uint8Array(bytes));
}

async function checkIdentity(verifyIdentity, key, token) {
  const identity = await verifyIdentity(key);
  if (!identity || typeof identity.id !== 'string' || !identity.id.trim()
      || identity.aal !== 'aal2' || identity.active !== true
      || !['admin', 'user'].includes(identity.role)) return null;
  // Bind the subject to this cookie without persisting the ID, role or Auth material.
  return { binding: await digest(token + ':' + identity.id), role: identity.role };
}

// Compatible with SQLite-backed DurableObjectStorage. Only synchronous work runs
// in the transaction. The caller must route each key to the same storage across instances.
export function sqliteSessions(storage) {
  const sql = storage.sql;
  sql.exec(`CREATE TABLE IF NOT EXISTS admin_sessions (
    key TEXT PRIMARY KEY, binding TEXT NOT NULL, expires INTEGER NOT NULL,
    revision INTEGER NOT NULL
  )`);
  const tx = {
    get: key => sql.exec(
      'SELECT binding, expires, revision FROM admin_sessions WHERE key = ?', key
    ).toArray()[0],
    insert: (key, row) => sql.exec(
      'INSERT INTO admin_sessions (key, binding, expires, revision) VALUES (?, ?, ?, ?)',
      key, row.binding, row.expires, row.revision
    ),
    advance: key => sql.exec(
      'UPDATE admin_sessions SET revision = revision + 1 WHERE key = ?', key
    ),
    remove: key => sql.exec('DELETE FROM admin_sessions WHERE key = ?', key),
    expire: now => sql.exec('DELETE FROM admin_sessions WHERE expires <= ?', now),
  };
  return work => storage.transactionSync(() => work(tx));
}

// verifyIdentity must revalidate a server-side session through the signed, quota-checked
// adapter on each call. A missing provider after a restart must fail closed.
export function privateSessions({ transaction, verifyIdentity, signOut, now = Date.now }) {
  function active(tx, key) {
    const row = tx.get(key);
    if (!row) return null;
    if (row.expires <= now()) {
      tx.remove(key);
      return null;
    }
    return row;
  }

  async function issue() {
    try {
      const token = hex(crypto.getRandomValues(new Uint8Array(32)));
      const key = await digest(token);
      const identity = await checkIdentity(verifyIdentity, key, token);
      if (!identity) return reply(401);
      transaction(tx => {
        const time = now();
        tx.expire(time);
        tx.insert(key, { binding: identity.binding, expires: time + lifetime, revision: 0 });
      });
      return reply(204, null, token);
    } catch {
      return reply(503);
    }
  }

  async function read(cookieHeader) {
    const token = readCookie(cookieHeader);
    if (!token) return reply(401);
    try {
      const key = await digest(token);
      const revision = transaction(tx => {
        const row = active(tx, key);
        if (!row) return null;
        tx.advance(key);
        return row.revision + 1;
      });
      if (revision === null) return reply(401);
      const identity = await checkIdentity(verifyIdentity, key, token).catch(() => null);
      return transaction(tx => {
        const row = active(tx, key);
        if (!row || row.revision !== revision) return reply(409);
        if (!identity || identity.binding !== row.binding) {
          tx.remove(key);
          return reply(401);
        }
        return reply(200, { role: identity.role });
      });
    } catch {
      return reply(503);
    }
  }

  async function revoke(cookieHeader) {
    const token = readCookie(cookieHeader);
    if (!token) return { response: reply(401) };
    try {
      const key = await digest(token);
      const removed = transaction(tx => {
        if (!active(tx, key)) return false;
        tx.remove(key);
        return true;
      });
      if (!removed) return { response: reply(401) };
      // The caller sends this response immediately. A late sign-out only resolves
      // a boolean and cannot write cookies or change the state of a newer session.
      const response = reply(204, null, '');
      const settled = Promise.resolve().then(() => signOut(key)).then(result => result === true, () => false);
      return { response, settled };
    } catch {
      return { response: reply(503) };
    }
  }

  return { issue, read, revoke };
}
