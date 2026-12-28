"use client";

import { notifyComparison } from "@/components/courses/ComparisonNotice";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ShieldCheck, ArrowRight, Bell, BookOpen, Building2, CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, Clock, Globe, GraduationCap, MapPin, Search, SlidersHorizontal, Star, X } from 'lucide-react';
import { catalogoEstatico, isUpdateCareerGoalCourse } from '@/lib/supabase';
import { loadCatalog } from '@/lib/catalog-export';
import { homeGroups, badge, detailPath, programs, pair, availability, choices, durations, facetCounts, labels, matches, orders, price, results, start, type Program } from '@/lib/catalog-search';
import './catalog.css';

const values = (courses: Program[], field: keyof Program) =>
  [...new Set(courses.map(c => c[field]).filter((value): value is string => typeof value === 'string' && !!value))].sort();
const names = { ...availability, ...durations, update: "Actualizarme" } as Record<string, string>;
const flags: Record<string, string> = { Perú: '🇵🇪', Colombia: '🇨🇴', México: '🇲🇽', Chile: '🇨🇱' };
const currency = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const date = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeZone: 'UTC' });

function Initials({ name }: { name:string }) {
  const words = name.trim().split(/\s+/).slice(0,2);
  const tone = (words.at(-1)?.codePointAt(0) || 0) % 4;
  return <span className="initials" data-tone={tone} aria-hidden>{words.map(word => word[0]).join('').toUpperCase()}</span>;
}

const countLabel = (n:number) => n === 1 ? '1 programa' : n + ' programas';

export function ProgramCard({ course, compact, selected, toggle, today, back }: {
  today: Date; back: string;
  course: Program; compact: boolean; selected: boolean; toggle: () => void;
}) {
  const href = detailPath(course) + (course.edition_id && back ? '&return=' + encodeURIComponent(back) : '');
  const amount = price(course);
  const begins = start(course);
  const period = begins ? date.format(begins) : 'Sin confirmar';
  const status = badge(course, today);
  return (
    <article className={course.sponsored === true ? 'program featured' : 'program'}>
      {course.sponsored === true && <div className="sponsor"><Star size={14}/> Patrocinado</div>}
      <div className="program-top">
        <Initials name={course.institution_name}/>
        <div>
          <h3>{course.edition_id ? <a className="card-link" href={href}>{course.name}</a> :
            <Link prefetch={false} href={href} className="card-link">{course.name}</Link>}</h3>
          <p>{!compact && <Building2 size={13}/>}<span>{course.institution_name}</span>{course.country && ' · ' + course.country}</p>
        </div>
        {!compact && <span className={course.enrollmentOpen ? 'status open' : begins ? 'status upcoming' : 'status'}>
          {course.enrollmentOpen ? <CheckCircle2 size={13}/> : <Clock size={13}/>}{status}
        </span>}
      </div>
      <div className="tags">
        {course.category && <span>{course.category}</span>}
        {course.mode && <span><Globe size={13}/>{course.mode}</span>}
        {course.duration && <span><Clock size={13}/>{course.duration}</span>}
        {!compact && course.certification && <span><GraduationCap size={13}/>{course.certification}</span>}
      </div>
      <div className="program-bottom">
        {compact ? <>
          <strong>{amount ? 'S/ ' + currency.format(amount) : 'A consultar'}</strong>
          <span className={course.enrollmentOpen ? 'status open' : begins ? 'status upcoming' : 'status'}><CalendarDays size={13}/>{course.enrollmentOpen ? 'Abierto' : period}</span>
        </> : <dl>
          <div><dt>Precio</dt><dd>{amount ? 'S/ ' + currency.format(amount) : 'A consultar'}</dd></div>
          <div><dt>Duración</dt><dd>{course.duration || 'Sin confirmar'}</dd></div>
          <div><dt>Modalidad</dt><dd>{course.mode || 'Sin confirmar'}</dd></div>
          <div><dt>Próximo inicio</dt><dd>{period}</dd></div>
        </dl>}
        <div className="actions">
          <button type="button" className="outline" aria-pressed={selected}
            title={selected ? 'Retirar de la comparativa' : 'Agregar a comparativa'} onClick={toggle}>
            {selected ? 'Quitar' : 'Comparar'}
          </button>
          {compact && <button className="interest" type="button" disabled title="Acción de muestra">Me interesa</button>}
          {compact ? course.edition_id ? <a href={href}>Ver detalle</a> : <Link prefetch={false} href={href}>Ver detalle</Link> :
            <button className={begins || course.enrollmentOpen ? 'primary' : 'outline'} type="button" disabled
              title="Acción de muestra">
              {begins || course.enrollmentOpen ? 'Me interesa' : <><Bell size={15}/> Avisarme</>}
            </button>}
        </div>
      </div>
    </article>
  );
}

type Selection = { list: Program[]; change: (items: Program[]) => void };
export default function HomeContent({ initialCourses, offline = false, selection }: {
  initialCourses: Program[]; offline?: boolean; selection?: Selection;
}) {
  const initial = useSearchParams();
  const [query, setQuery] = useState(() => new URLSearchParams(initial.toString()));
  const [searchInput, setSearchInput] = useState(query.get('q') || '');
  const [showFilters, setShowFilters] = useState(false);
  const resultTitle = useRef<HTMLHeadingElement>(null);
  const enteringResults = useRef(false);
  const filterButton = useRef<HTMLButtonElement>(null);
  function closeFilters() {
    setShowFilters(false);
    filterButton.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
  const [catalog, setAllCourses] = useState(initialCourses);
  const allCourses = selection ? initialCourses : catalog;
  const [showCountries,setShowCountries] = useState(false);
  const home = useMemo(() => homeGroups(allCourses), [allCourses]);
  const [loading, setLoading] = useState(!selection && !offline && initialCourses.length === 0);
  const [failed, setFailed] = useState(false);
  const [legacyList, setCompareList] = useState<Program[]>([]);
  const compareList = selection ? selection.list : legacyList;
  const [limit, setLimit] = useState(false);
  const [isCompareInitialized, setIsCompareInitialized] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const resultView = query.has('vista') || Array.from(query.keys()).some(k => k in labels);
  const today = new Date();
  today.setUTCHours(0, 0, 0, 0);
  const eligible = query.get('goal') === 'update'
    ? allCourses.filter(c => isUpdateCareerGoalCourse(c.duration, c.mode)) : allCourses;
  const result = results(eligible, query, today);
  const institutionNames = new Map(home.institutions.map(i => [i.name === i.label ? i.name : '@'+i.slug,i.label]));
  const institutions = Array.from(institutionNames.keys()).sort();
  const countries = values(allCourses, 'country');
  const legacy = !selection && !home.featured.length && !allCourses.some(c => typeof c.sponsored === 'boolean');
  const countryLinks = showCountries ? home.countries : home.countries.slice(0,3);

  function commit(next: URLSearchParams, scroll = false) {
    clearTimeout(timer.current);
    const value = next.toString();
    if (value !== query.toString()) {
      const url = offline ? '#?' + value : location.pathname + (value ? '?' + value : '');
      history.pushState(null, '', url);
      enteringResults.current = !resultView;
      setQuery(next);
    }
    setSearchInput(next.get('q') || '');
    if (scroll) window.scrollTo(0, 0);
  }

  function change(key: string, value: string | string[], reset = false) {
    const next = reset ? new URLSearchParams() : new URLSearchParams(query);
    next.set('vista', 'resultados');
    // A filter can be applied before the search debounce has fired.
    const draft = searchInput.trim();
    const pending = !reset && key !== 'q' && draft !== (query.get('q') || '');
    if (pending) {
      if (draft) next.set('q', draft);
      else next.delete('q');
      if (key === 'page') value = '';
    }
    if (key !== 'page' || pending) next.delete('page');
    next.delete(key);
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item) next.append(key, item);
    }
    commit(next, key === 'page');
  }

  // Only an explicit search from home moves focus. Let history restore its own position.
  useLayoutEffect(() => {
    if (!resultView || !enteringResults.current) return;
    enteringResults.current = false;
    window.scrollTo({ top: 0, behavior: 'instant' });
    const filtersOpen = showFilters && filterButton.current?.offsetWidth;
    (filtersOpen ? filterButton : resultTitle).current?.focus({ preventScroll: true });
  }, [resultView, showFilters]);

  useEffect(() => {
    const restore = () => {
      enteringResults.current = false;
      clearTimeout(timer.current);
      const next = new URLSearchParams(offline ? location.hash.slice(1) : location.search);
      setQuery(next);
      setSearchInput(next.get('q') || '');
      setShowFilters(false);
    };
    window.addEventListener('popstate', restore);
    return () => {
      clearTimeout(timer.current);
      window.removeEventListener('popstate', restore);
    };
  }, [offline]);

  useEffect(() => {
    if (offline || selection) return;
    try {
      if (catalogoEstatico) localStorage.removeItem('StudIAMatch_courses_cache');
      const previous = JSON.parse(localStorage.getItem('StudIAMatch_compare_list') || '[]');
      if (Array.isArray(previous)) setCompareList(initialCourses.filter(c => previous.some(row => row?.id === c.id)).slice(0, 3));
    } catch {}
    setIsCompareInitialized(true);
  }, [offline, initialCourses, selection]);

  useEffect(() => {
    if (isCompareInitialized && !selection) {
      const stored = process.env.NEXT_PUBLIC_CATALOGO_FREE ? compareList.map(({ id }) => ({ id })) : compareList;
      try { localStorage.setItem('StudIAMatch_compare_list', JSON.stringify(stored)); } catch {}
    }
  }, [compareList, isCompareInitialized, selection]);

  // Browser focus scrolling does not account for the sticky search and comparison bars.
  function reveal(control: Element) {
    const root = control.closest('.catalog');
    if (!root || !control.closest('.results main')) return;
    const top = root.querySelector('.sticky-search')?.getBoundingClientRect().bottom ?? 0;
    const bottom = root.querySelector('.compare-bar')?.getBoundingClientRect().top ?? window.innerHeight;
    const box = control.getBoundingClientRect();
    if (box.bottom > bottom - 8) window.scrollBy(0, box.bottom - bottom + 12);
    else if (box.top < top + 8) window.scrollBy(0, box.top - top - 12);
  }
  useEffect(() => {
    if (document.activeElement) reveal(document.activeElement);
  }, [limit, compareList]);

  function choose(list: Program[]) {
    setLimit(list.length > 3);
    if (list.length <= 3) (selection?.change ?? setCompareList)(list);
  }
  function toggle(course: Program) {
    const rest = compareList.filter(c => pair(c) !== pair(course));
    notifyComparison(rest.length < compareList.length ? 'remove' : compareList.length >= 3 ? 'limit' : 'add');
    choose(rest.length < compareList.length ? rest : [...compareList, course]);
  }

  const fetchData = async () => {
    const data = (await loadCatalog(fetch)).map(entry => entry.display);
    setAllCourses(data);
    setFailed(false);
    try { localStorage.setItem('StudIAMatch_courses_cache', JSON.stringify({ data, timestamp: Date.now() })); } catch {}
  };

  useEffect(() => {
    if (offline || selection || catalogoEstatico) return;
    const refresh = () => fetchData().catch(() => setFailed(true)).finally(() => setLoading(false));
    refresh();
    const interval = setInterval(refresh, 300000);
    return () => clearInterval(interval);
  }, [offline, selection]);

  const cards = (courses: Program[], compact: boolean) => courses.map(course =>
    <ProgramCard key={course.id} course={course} compact={compact}
      today={today} back={query.toString()} selected={compareList.some(c => pair(c) === pair(course))} toggle={() => toggle(course)}/>);
  const field = (key: 'area' | 'modalidad' | 'pais' | 'inst' | 'tipo' | 'duration' | 'disponibilidad' | 'goal',
    name: string, options: string[]) => {
    const selected = choices(query, key);
    const counts = key === 'disponibilidad' || key === 'duration' || key === 'goal'
      ? null : facetCounts(eligible, query, today, key);
    const radio = key === 'disponibilidad';
    return <fieldset key={key}>
      <legend>{name}</legend>
      {(radio ? ['', ...options] : options).map(option => {
        const next = new URLSearchParams(query);
        if (option) next.set(key, option);
        else next.delete(key);
        const candidates = key === 'goal'
          ? allCourses.filter(c => isUpdateCareerGoalCourse(c.duration, c.mode)) : eligible;
        const count = key === 'inst' && option.startsWith('@')
          ? programs(eligible.filter(c => matches(c,next,today))).length
          : counts ? counts.get(option) || 0 : programs(candidates.filter(c => matches(c, next, today))).length;
        const checked = option ? selected.includes(option) : !selected.length;
        return <label key={option} className={radio ? 'availability' : undefined}>
          <input type={radio ? 'radio' : 'checkbox'} name={key} value={option} checked={checked}
            onChange={() => change(key, radio ? option : checked
              ? selected.filter(value => value !== option) : [...selected, option])}/>
          {key === 'pais' && flags[option]}{option ? (key === 'inst' ? institutionNames.get(option) : names[option] || option) : 'Todos'}<span>{count}</span>
        </label>;
      })}
      {!options.length && <p>Sin información</p>}
      {radio && !allCourses.some(c => typeof c.enrollmentOpen === 'boolean') &&
        <p>Inscripciones sin confirmar</p>}
    </fieldset>;
  };
  const search = <form className="search-box" role="search" onSubmit={e => { e.preventDefault(); change('q', searchInput.trim()); }}>
    <Search size={22} aria-hidden/>
    <input type="search" aria-label="Buscar programas" placeholder="Ej: Data Science, desarrollo web, institución..." value={searchInput}
      onChange={e => {
        const value = e.target.value;
        setSearchInput(value);
        clearTimeout(timer.current);
        if (resultView) timer.current = window.setTimeout(() => change('q', value.trim()), 300);
      }}/>
    <button type="submit" className="primary">{resultView ? 'Buscar' : 'Buscar programas'}</button>
  </form>;
  const searchAll = (key: string, value: string) => change(key, value, true);
  function section(title: string, items: Program[], filter: string) {
    return <section className="section" aria-label={title}>
      <div className="section-head">
        <h2>{filter ? <span className="open-dot" aria-hidden/> : <Star size={22} aria-hidden/>}{title}</h2>
        {!!items.length && <button onClick={() => searchAll('disponibilidad', filter)}>
          {filter ? 'Ver todas las abiertas' : 'Ver catálogo'} <ArrowRight size={16}/></button>}
      </div>
      {items.length ? <div className="program-grid">{cards(items, true)}</div> :
        <p className="notice">{filter ? 'Sin programas orgánicos con apertura confirmada.' : 'Sin programas destacados por ahora.'}</p>}
    </section>;
  }

  if (failed && !selection) return <div className="catalog-message" role="alert">
    No se pudo confirmar el catálogo.
    <button onClick={() => fetchData().catch(() => setFailed(true))}>Reintentar</button>
  </div>;
  return <div className="catalog" onFocusCapture={event => reveal(event.target)}>
    {resultView ? <>
      <div className="sticky-search">
        <div className="strip">
          {search}
          <button ref={filterButton} className="mobile-filter" aria-expanded={showFilters} aria-controls="filters"
            onClick={() => { if (showFilters) closeFilters(); else { setShowFilters(true); window.scrollTo(0, 0); } }}>
            <SlidersHorizontal size={18}/> Filtros
          </button>
          <div className="active-filters flex-wrap" role="group" aria-label="Filtros activos">
          {Object.keys(labels).some(key => query.has(key)) && <span>Filtros activos</span>}
          {Object.entries(labels).map(([key, label]) => {
            const active = choices(query, key);
            return active.map(value => <button key={key + ':' + value}
              aria-label={'Quitar ' + label + ': ' + (key === 'inst' ? institutionNames.get(value) || value : names[value] || value)}
              onClick={() => change(key, active.filter(item => item !== value))}>
              {key === 'min' || key === 'max' ? label + ' ' + value : key === 'inst' ? institutionNames.get(value) || value : names[value] || value}<X size={14}/>
            </button>);
          })}
          {Object.keys(labels).some(key => query.has(key)) &&
            <button className="clear shrink-0" onClick={() => searchAll('q', '')}>Limpiar todo</button>}
          </div>
        </div>
      </div>
      <div className="results">
        <aside id="filters" className={showFilters ? 'filters visible' : 'filters'}>
          {field('disponibilidad', 'Disponibilidad', Object.keys(availability))}
          {field('area', 'Área', values(allCourses, 'category'))}
          {field('modalidad', 'Modalidad', values(allCourses, 'mode'))}
          {field('pais', 'País', countries)}
          <fieldset>
            <legend>Precio (S/)</legend>
            <div className="prices">
              {['min', 'max'].map(key => <input type="number" min="0" step="0.01" inputMode="decimal" key={key} aria-label={labels[key as 'min' | 'max']}
                placeholder={key === 'min' ? 'Desde' : 'Hasta'} value={query.get(key) || ''}
                onChange={e => change(key, e.target.value)}/>)}
            </div>
          </fieldset>
          {field('duration', 'Duración', Object.keys(durations))}
          {field('inst', 'Institución', institutions)}
          {field('tipo', 'Tipo', values(allCourses, 'course_type'))}
          {field('goal', 'Objetivo', ['update'])}
          <button className="mobile-filter primary" onClick={closeFilters}>Ver resultados</button>
        </aside>
        <main>
          <div className="result-header">
            <h1 ref={resultTitle} tabIndex={-1} role="status"><strong>{result.total} {result.total === 1 ? 'programa' : 'programas'}</strong> {result.total === 1 ? 'encontrado' : 'encontrados'}
              {query.get('q') && ' para «' + query.get('q') + '»'}
              {['area','pais','modalidad'].some(key => query.has(key)) && ' en ' + ['area','pais','modalidad'].flatMap(key => choices(query, key)).filter(Boolean).join(' · ')}
            </h1>
            <label>Ordenar
              <select value={query.get('sort') || 'relevance'} onChange={e => change('sort', e.target.value)}>
                {Object.entries(orders).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
          </div>
          {loading ? <p className="notice">Cargando programas…</p> :
            result.total ? <div className="list">{cards(result.items, false)}</div> :
            <div className="notice"><h2>Sin resultados</h2><p>Prueba otro término o retira algún filtro.</p>
              <button onClick={() => searchAll('q','')}>Limpiar todo</button>
            </div>}
          {result.pages > 1 && <nav className="pagination" aria-label="Paginación">
            <span className="page-summary">Página {result.page} de {result.pages}</span>
            <button disabled={result.page === 1} aria-label="Página anterior" onClick={() => change('page', String(result.page-1))}><ChevronLeft size={18}/></button>
            {Array.from({length: result.pages}, (_, index) => index+1).filter(p => p === 1 || p === result.pages || Math.abs(p-result.page) <= 1 || (result.page === 1 && p === 3))
              .map((p, i, shown) => <span key={p}>{i > 0 && p - shown[i-1] > 1 && <span aria-hidden>...</span>}
                <button aria-current={p === result.page ? 'page' : undefined} onClick={() => change('page', String(p))}>{p}</button></span>)}
            <button disabled={result.page === result.pages} aria-label="Página siguiente" onClick={() => change('page', String(result.page+1))}><ChevronRight size={18}/></button>
          </nav>}
        </main>
      </div>
    </> : <>
      <section className="hero">
        <div className="hero-content">
          <span className="eyebrow"><MapPin size={15}/> El comparador de programas tech de LATAM</span>
          <h1>Encuentra el programa que<br/> cambiará tu <em>carrera tech</em></h1>
          <p>Compara precios, fechas de inicio y contenidos de bootcamps e instituciones en toda la región.</p>
          {search}
          <div className="areas">
            {values(allCourses, 'category').slice(0, 6).map(area => <button key={area} onClick={() => change('area', area)}>{area}</button>)}
            <button onClick={() => { change('area', ''); setShowFilters(true); }}>··· Ver más áreas</button>
          </div>
          <div className="hero-stats">
            <span><b><BookOpen size={20}/>{home.count}</b>Programas</span>
            <span><b><Globe size={20}/>{home.countries.length || (home.count ? '—' : 0)}</b>Países</span>
            <span><b><Building2 size={20}/>{home.institutions.length}</b>Instituciones</span>
            <span><b><CheckCircle2 size={20}/>{home.openCount ?? '—'}</b>Abiertas confirmadas</span>
          </div>
        </div>
      </section>
      <main className="home-content" id="programas">
        {!home.count ? <p id="instituciones" className="notice section" role="status">{loading ? 'Cargando programas…' :
          'No hay programas disponibles por ahora.'}</p> : <>
          <section className="institutions section" id="instituciones">
            <h2>Instituciones en la plataforma</h2>
            <div>{home.institutions.map(({slug,name,label,count}) => <button key={slug}
              onClick={() => searchAll('inst', label === name ? name : '@'+slug)}>
              <Initials name={name}/><span><span>{label}</span><small>{countLabel(count)}</small></span>
            </button>)}</div>
          </section>
          {legacy ? section('Programas del catálogo', programs(allCourses).slice(0,6), '') :
            section('Programas destacados',home.featured,'')}
          {section('Inscripciones abiertas ahora', home.organic, 'open')}
          <section className="section" aria-label="Explorar por país">
            <div className="section-head"><h2><Globe size={22} aria-hidden/>Explorar por país</h2>
              {home.countries.length > 3 && <button aria-expanded={showCountries} aria-controls="home-countries"
                onClick={() => setShowCountries(!showCountries)}>{showCountries ? 'Ver menos' : 'Ver más países'} <ArrowRight size={16}/></button>}
            </div>
            {countryLinks.length ? <div className="program-grid" id="home-countries">{countryLinks.map(([country,count]) =>
              <button className="country" key={country} onClick={() => searchAll('pais',country)}>
                <span className="flag" aria-hidden>{flags[country] || <Globe size={28}/>}</span>
                <span>{country}<small>{countLabel(count)} {count === 1 ? 'disponible' : 'disponibles'}</small></span><ArrowRight size={18}/>
              </button>)}</div> : <p className="notice">Países sin confirmar.</p>}
          </section>
        </>}
        <section id="como-funciona" className="how">
          <ShieldCheck size={30} aria-hidden/><div><h2>Elige tu próximo programa</h2><p>Creemos que elegir bien tu próximo programa es el primer paso de tu carrera tech. Estamos aquí para que esa decisión sea la correcta.</p></div>
          <details><summary>Cómo funciona</summary><p>Busca, filtra y selecciona hasta tres programas para compararlos.</p></details>
        </section>
      </main>
    </>}
    {compareList.length > 0 && <div className="compare-bar">
      {limit && <span role="status">Máximo tres. Retira una opción para agregar otra.</span>}
      <span>{selection ? (compareList.length === 1 ? '1 edición' : compareList.length + ' ediciones') : countLabel(compareList.length)}</span>
      <button onClick={() => { choose([]); notifyComparison('clear'); }}>Limpiar</button>
      {selection ? <a className="primary" href={'/compare/?pairs=' + compareList.map(pair).join(',') +
        '&return=' + encodeURIComponent(query.toString())}>Comparar</a> :
      <Link prefetch={false} className="primary" href={'/compare?ids=' + compareList.map(c => c.id).join(',') +
        (resultView ? '&return=' + encodeURIComponent(query.toString()) : '')}>Comparar</Link>}
    </div>}
  </div>;
}
