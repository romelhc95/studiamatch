import { parseMark, readEditions, type EditionPage, type Snapshot } from './catalog-editions';

// Local experiment, per visible comparison. Never extend the server deadline.
const interval = 60_000;
const timeout = 15_000;
const markKey = 'StudIAMatch_editions_mark_v1';
type Load = (offset: number, signal: AbortSignal, probe: boolean) => Promise<EditionPage>;

export function watchEditions(load: Load, comparing: (snapshot: Snapshot) => boolean,
  show: (state: Snapshot | 'loading' | 'error') => void, now = () => performance.now()) {
  let active: AbortController | undefined;
  let timer: number | undefined;
  function cancel() {
    window.clearTimeout(timer);
    active?.abort();
    active = undefined;
  }
  function pause() {
    cancel();
    show('loading');
  }
  async function refresh(prior?: Snapshot) {
    cancel();
    if (document.hidden) return;
    if (prior && now() >= prior.deadline) prior = undefined;
    if (!prior) show('loading');
    const current = active = new AbortController();
    const live = () => current === active && !current.signal.aborted && !document.hidden;
    const stop = Math.min(now() + timeout, prior?.deadline ?? Infinity);
    function fail() {
      if (current !== active) return;
      window.clearTimeout(timer);
      current.abort();
      show('error');
    }
    timer = window.setTimeout(fail, stop - now());
    try {
      const before = window.sessionStorage.getItem(markKey);
      const snapshot = await readEditions(offset => {
        if (!live() || now() >= stop) throw new Error();
        return load(offset, current.signal, !!prior && offset === 0);
      }, now, prior && { previous:prior, changed:() => { if (live()) show('loading'); } }, parseMark(before));
      if (!live()) return;
      // Only this still-live, confirmed read may advance the watermark. An
      // abandoned cycle or a concurrent change must not overwrite another one.
      if (window.sessionStorage.getItem(markKey) !== before) throw new Error();
      const { generation, time, digest, until, deadline } = snapshot;
      const next = JSON.stringify({ generation, time, digest, until, deadline:performance.timeOrigin + deadline });
      const remaining = snapshot.deadline - now();
      if (remaining <= 0 || now() >= stop) throw new Error();
      if (before !== next) window.sessionStorage.setItem(markKey, next);
      window.clearTimeout(timer);
      const probe = remaining > interval && comparing(snapshot);
      timer = window.setTimeout(() => {
        if (live()) void refresh(probe ? snapshot : undefined);
      }, probe ? interval : Math.min(remaining, 2147483647));
      show(snapshot);
    } catch {
      if (live()) fail();
    }
  }
  function resume() { if (document.hidden) pause(); else if (!active) void refresh(); }
  function shown(e: PageTransitionEvent) { if (e.persisted) resume(); }
  document.addEventListener('visibilitychange', resume);
  window.addEventListener('pagehide', pause);
  window.addEventListener('pageshow', shown);
  resume();
  return () => {
    cancel();
    document.removeEventListener('visibilitychange', resume);
    window.removeEventListener('pagehide', pause);
    window.removeEventListener('pageshow', shown);
  };
}
