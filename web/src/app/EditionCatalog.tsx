'use client';

import { useEffect, useRef, useState } from 'react';
import { CatalogGuide } from '@/components/CatalogGuide';
import { notifyComparison } from '@/components/courses/ComparisonNotice';
import { EditionBar } from '@/components/courses/EditionBar';
import CoursePublicRenderer, { type CoursePublicTab } from '@/components/courses/CoursePublicRenderer';
import type { Snapshot } from '@/lib/catalog-editions';
import { watchEditions } from '@/lib/edition-watch';
import { detailPath, pair, programs, type Program } from '@/lib/catalog-search';
import { Comparison } from './compare/CompareContent';
import HomeContent from './HomeContent';

const storage = 'StudIAMatch_editions_v1';

async function load(offset: number, signal: AbortSignal, probe: boolean) {
  const allowed=process.env.SM_CERT_LIVE==='1'
    ? location.origin==='https://certificacion.studiamatch.com'
    : ['127.0.0.1','localhost','[::1]'].includes(location.hostname);
  if (process.env.SM_CATALOG_EDITIONS !== '1' || !allowed)
    throw new Error('Origen de ediciones no disponible');
  const url = new URL('/catalog/editions?offset=' + offset, location.origin);
  const response = await fetch(url, {
    // The local service may limit the first page. Older readers can ignore this hint.
    headers:probe ? { 'X-Catalog-Limit':'1' } : undefined,
    credentials:'omit', mode:'same-origin', cache:'no-store', redirect:'error', signal,
  });
  if (response.status !== 200 || response.redirected || response.url !== url.href ||
      response.headers.get('content-type')?.split(';')[0].trim() !== 'application/json') throw new Error('Catálogo no disponible');
  return response.json();
}

// Read-only entry for a same-origin edition service. Never merge with an H2 snapshot.
export default function EditionCatalog() {
  const [attempt, retry] = useState(0);
  const [state, setState] = useState<Snapshot | 'loading' | 'error'>('loading');
  useEffect(() => watchEditions(load, snapshot => {
    if(process.env.SM_CERT_LIVE==='1')return true;
    if (location.pathname.replace(/\/$/, '') !== '/compare') return false;
    const params = new URLSearchParams(location.search);
    return !!comparison(snapshot.rows,params,storedRows(snapshot.rows))?.length;
  }, setState), [attempt]);
  if (state === 'loading') return <p className="catalog-message" role="status">Cargando programas…</p>;
  if (state === 'error') return <div className="catalog-message" role="alert">No se pudo confirmar el catálogo.
    <button onClick={() => retry(attempt+1)}>Reintentar</button></div>;
  if(process.env.SM_CERT_LIVE==='1' && !state.rows.length && location.pathname==='/')
    return <main><p className="catalog-message" role="status">No hay programas disponibles</p><CatalogGuide /></main>;
  return <Confirmed key={state.digest} snapshot={state}/>;
}

function canChange(s: Snapshot) { return !document.hidden && performance.now() < s.deadline; }

function storedRows(rows: Program[]) {
  try {
    const stored = JSON.parse(localStorage.getItem(storage) || '[]');
    if (Array.isArray(stored)) return [...new Set(stored)].slice(0,3)
      .map(k => rows.find(c => pair(c) === k)).filter((c): c is Program => !!c);
  } catch {}
  return [];
}

function comparison(rows: Program[], params: URLSearchParams, chosen: Program[]) {
  if (params.getAll('pairs').length === 1 && params.get('pairs') === '' && !params.has('ids')) return [];
  const keys = params.has('pairs') ? params.get('pairs')!.split(',') : chosen.map(pair);
  const selected = keys.map(k => rows.find(c => pair(c) === k)).filter((c): c is Program => !!c);
  if (!selected.length || selected.length !== keys.length || new Set(keys).size !== keys.length ||
    keys.length > 3 || params.getAll('pairs').length > 1 || params.has('ids')) return null;
  return selected;
}

function Confirmed({ snapshot }: { snapshot: Snapshot }) {
  const [tab, setTab] = useState<CoursePublicTab>('info');
  const rows = snapshot.rows;
  const [chosen, setChosen] = useState<Program[]>(() => storedRows(rows));
  const persisted = useRef<Program[] | null>(null);
  const deadline = snapshot.deadline;
  useEffect(() => {
    // A shorter lease alone must not overwrite a choice made in another tab.
    if (persisted.current === chosen || document.hidden || performance.now() >= deadline) return;
    persisted.current = chosen;
    try { localStorage.setItem(storage, JSON.stringify(chosen.map(pair))); } catch {}
  }, [chosen,deadline]);
  const params = new URLSearchParams(location.search);
  const back = '/?' + new URLSearchParams(params.get('return') || 'vista=resultados').toString();
  const unavailable = <div className="catalog-message" role="status">
    Edición no disponible. <a href={back}>Elegir de nuevo</a></div>;
  if (location.pathname === '/') {
    return <HomeContent initialCourses={rows} selection={{list:chosen,change:setChosen}}/>;
  }
  if (location.pathname.replace(/\/$/, '') === '/compare') {
    const selected = comparison(rows,params,chosen);
    if (!selected) return unavailable;
    return <Comparison courses={selected} returnUrl={back} handleRemove={key => {
      if (!canChange(snapshot)) return;
      const next = selected.filter(c => pair(c) !== key);
      params.set('pairs', next.map(pair).join(','));
      history.replaceState(history.state, '', '/compare/?' + params);
      setChosen(next);
      notifyComparison('remove');
    }}/>;
  }
  const siblings = rows.filter(c => detailPath(c).split('?')[0] === location.pathname.replace(/\/?$/, '/'));
  const selected = params.has('edition') ? siblings.find(c => pair(c) === params.get('edition')) : programs(siblings)[0];
  if (!selected || params.getAll('edition').length > 1) return unavailable;
  return <>
    <EditionBar selected={selected} navigation={{ selected, siblings, chosen, back, setChosen }}/>
    <CoursePublicRenderer course={selected} hideContact={!selected.informationReference} informationReference={selected.informationReference} activeTab={tab} onActiveTabChange={setTab}/>
  </>;
}
