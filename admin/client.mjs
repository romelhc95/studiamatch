// Only the current request may paint the UI. Cross-tab events carry no identity or tokens.
export function controller({ request, render, broadcast }) {
  let generation = 0;
  let csrf = null;
  let pending = false;

  function show(state, error = false) {
    csrf = state.csrf ?? null;
    render({
      phase: state.phase, error,
      ...(state.phase === 'active' ? { id: state.id, name: state.name, role: state.role } : {}),
    });
  }

  function invalidate() {
    generation += 1;
    show({ phase: 'checking' });
    return generation;
  }

  async function refresh() {
    const sequence = invalidate();
    try {
      const state = await request('session');
      if (generation === sequence) show(state);
    } catch {
      if (generation === sequence) show({ phase: 'denied' }, true);
    }
  }

  async function change(action, data) {
    if (pending) return;
    pending = true;
    const token = csrf;
    const sequence = invalidate();
    broadcast('changing');
    try {
      let current = token;
      if (!current && action === 'login') {
        const started = await request('start', {});
        if (generation !== sequence) return;
        current = started.csrf;
      }
      if (!current || generation !== sequence) throw new Error('Sesión ausente');
      const result = await request(action, data, current);
      if (generation !== sequence) return;
      if (result.phase === 'denied' || result.phase === 'stale') {
        const state = await request('session');
        if (generation === sequence) show(state, true);
      } else {
        show(result);
      }
    } catch {
      if (generation === sequence) show({ phase: 'denied' }, true);
    } finally {
      pending = false;
      broadcast('changed');
    }
  }

  return {
    refresh,
    invalidate,
    receive(event) {
      if (event === 'changing') invalidate();
      if (event === 'changed') return refresh();
    },
    login: account => change('login', { account }),
    confirm: accepted => change('totp', { confirm: accepted }),
    logout: () => change('logout', {}),
  };
}

export async function request(action, body, csrf) {
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  if (action === 'start') headers['X-Admin-Start'] = '1';
  if (csrf) headers['X-CSRF'] = csrf;
  const result = await fetch('/access/' + action, {
    method: body ? 'POST' : 'GET', headers, body: body ? JSON.stringify(body) : undefined,
    credentials: 'same-origin', cache: 'no-store', redirect: 'error',
  });
  return result.json();
}
