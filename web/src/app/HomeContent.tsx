"use client";

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowRight, Bell, BookOpen, Building2, CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, Clock, Globe, GraduationCap, MapPin, Search, SlidersHorizontal, Star, X } from 'lucide-react';
import { catalogoEstatico, catalogoPro, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, COURSE_PUBLIC_FIELDS, cleanSlug, normalizeCourseNumbers, isUpdateCareerGoalCourse, type Institution } from '@/lib/supabase';
import { availability, durations, labels, matches, orders, price, results, start, type Program } from '@/lib/catalog-search';
import './catalog.css';

const values = (courses: Program[], field: keyof Program) =>
  [...new Set(courses.map(c => c[field]).filter((value): value is string => typeof value === 'string' && !!value))].sort();
const names = { ...availability, ...durations, update: "Actualizarme" } as Record<string, string>;
const flags: Record<string, string> = { Perú: '🇵🇪', Colombia: '🇨🇴', México: '🇲🇽' };
const currency = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });
const date = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeZone: 'UTC' });

function ProgramCard({ course, compact, selected, toggle }: {
  course: Program; compact: boolean; selected: boolean; toggle: () => void;
}) {
  const href = '/courses/' + cleanSlug(course.institution_slug || 'general') + '/' + course.slug;
  const amount = price(course);
  const begins = start(course);
  const period = begins ? date.format(begins) : 'Sin confirmar';
  const status = course.enrollmentOpen === true ? 'Inscripciones abiertas' :
    begins ? 'Inicio programado' : 'Fechas sin confirmar';
  return (
    <article className={course.sponsored === true ? 'program featured' : 'program'}>
      {course.sponsored === true && <div className="sponsor"><Star size={14}/> Patrocinado</div>}
      <div className="program-top">
        <span className="initials" aria-hidden>{course.institution_name.split(' ').slice(0, 2).map(word => word[0]).join('').toUpperCase()}</span>
        <div>
          <h3><Link prefetch={false} href={href} className="card-link">{course.name}</Link></h3>
          <p>{!compact && <Building2 size={13}/>}<span>{course.institution_name}</span>{course.country && ' · ' + course.country}</p>
        </div>
        {!compact && <span className={course.enrollmentOpen ? 'status open' : 'status'}>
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
          <span className={course.enrollmentOpen ? 'status open' : 'status'}><CalendarDays size={13}/>{course.enrollmentOpen ? 'Abierto' : period}</span>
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
          {compact ? <Link prefetch={false} href={href}>Ver detalle</Link> :
            <button className={begins || course.enrollmentOpen ? 'primary' : 'outline'} type="button" disabled
              title="Acción de muestra">
              {begins || course.enrollmentOpen ? 'Me interesa' : <><Bell size={15}/> Avisarme</>}
            </button>}
        </div>
      </div>
    </article>
  );
}

export default function HomeContent({ initialCourses, offline = false }: { initialCourses: Program[]; offline?: boolean }) {
  const initial = useSearchParams();
  const [query, setQuery] = useState(() => new URLSearchParams(initial.toString()));
  const [searchInput, setSearchInput] = useState(query.get('q') || '');
  const [showFilters, setShowFilters] = useState(false);
  const [allCourses, setAllCourses] = useState(initialCourses);
  const [loading, setLoading] = useState(!offline && initialCourses.length === 0);
  const [failed, setFailed] = useState(false);
  const [compareList, setCompareList] = useState<Program[]>([]);
  const [isCompareInitialized, setIsCompareInitialized] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const resultView = query.has('vista') || Array.from(query.keys()).some(k => k in labels);
  const today = new Date();
  today.setUTCHours(0, 0, 0, 0);
  const eligible = query.get('goal') === 'update'
    ? allCourses.filter(c => isUpdateCareerGoalCourse(c.duration, c.mode)) : allCourses;
  const result = results(eligible, query, today);
  const institutions = values(allCourses, 'institution_name');
  const countries = values(allCourses, 'country');
  const open = allCourses.filter(c => c.enrollmentOpen === true && !c.sponsored);
  const sponsored = allCourses.filter(c => c.sponsored === true);
  const featured = sponsored.length ? sponsored.slice(0, 6) : allCourses.slice(0, 6);

  function commit(next: URLSearchParams, scroll = false) {
    clearTimeout(timer.current);
    const value = next.toString();
    if (value !== query.toString()) {
      const url = offline ? '#?' + value : location.pathname + (value ? '?' + value : '');
      history.pushState(null, '', url);
      setQuery(next);
    }
    setSearchInput(next.get('q') || '');
    if (scroll) window.scrollTo(0, 0);
  }

  function change(key: string, value: string, reset = false) {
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
    if (value) next.set(key, value);
    else next.delete(key);
    commit(next, !resultView || key === 'page');
  }

  useEffect(() => {
    const restore = () => {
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
    if (offline) return;
    try {
      if (catalogoPro) localStorage.removeItem('StudIAMatch_courses_cache');
      const previous = JSON.parse(localStorage.getItem('StudIAMatch_compare_list') || '[]');
      if (Array.isArray(previous)) setCompareList(initialCourses.filter(c => previous.some(row => row?.id === c.id)).slice(0, 3));
    } catch {}
    setIsCompareInitialized(true);
  }, [offline, initialCourses]);

  useEffect(() => {
    if (isCompareInitialized) {
      const stored = process.env.NEXT_PUBLIC_CATALOGO_FREE ? compareList.map(({ id }) => ({ id })) : compareList;
      try { localStorage.setItem('StudIAMatch_compare_list', JSON.stringify(stored)); } catch {}
    }
  }, [compareList, isCompareInitialized]);

  function toggle(course: Program) {
    setCompareList(previous => previous.some(c => c.id === course.id)
      ? previous.filter(c => c.id !== course.id) : previous.length < 3 ? [...previous, course] : previous);
  }

  const fetchData = async () => {
    const headers = { apikey: SUPABASE_PUBLISHABLE_KEY };
    const responses = await Promise.all([
      fetch(SUPABASE_URL + '/rest/v1/courses_public_effective?select=' + COURSE_PUBLIC_FIELDS + '&order=created_at.desc', { headers }),
      fetch(SUPABASE_URL + '/rest/v1/institutions?select=id,name,slug', { headers }),
      fetch(SUPABASE_URL + '/rest/v1/categories?select=id,name', { headers }),
    ]);
    if (responses.some(r => r.status !== 200)) throw new Error('Lectura incompleta');
    const [courses, institutions, categories] = await Promise.all(responses.map(r => r.json()));
    if (![courses, institutions, categories].every(Array.isArray)) throw new Error('Catálogo inválido');
    const range = responses[0].headers.get('Content-Range');
    if (range && Number(range.split('/')[1]) !== courses.length) throw new Error('Lectura incompleta');
    const data: Program[] = courses.map((course: Program & { institution_id: string }) => {
      const institution = institutions.find((i: Institution) => i.id === course.institution_id);
      if (!institution?.name || !institution.slug) throw new Error('Institución ausente');
      return normalizeCourseNumbers({
        ...course, institution_name: institution.name, institution_slug: institution.slug,
        category: categories.find((c: {id: string}) => c.id === course.category_id)?.name || course.category,
      });
    });
    setAllCourses(data);
    setFailed(false);
    try { localStorage.setItem('StudIAMatch_courses_cache', JSON.stringify({ data, timestamp: Date.now() })); } catch {}
  };

  useEffect(() => {
    if (offline || catalogoEstatico) return;
    const refresh = () => fetchData().catch(() => setFailed(true)).finally(() => setLoading(false));
    refresh();
    const interval = setInterval(refresh, 300000);
    return () => clearInterval(interval);
  }, [offline]);

  const cards = (courses: Program[], compact: boolean) => courses.map(course =>
    <ProgramCard key={course.id} course={course} compact={compact}
      selected={compareList.some(c => c.id === course.id)} toggle={() => toggle(course)}/>);
  const field = (key: string, name: string, options: string[]) =>
    <fieldset key={key}>
      <legend>{name}</legend>
      {options.map(option => {
        const next = new URLSearchParams(query);
        next.delete(key);
        next.set(key, option);
        const candidates = key === 'goal'
          ? allCourses.filter(c => isUpdateCareerGoalCourse(c.duration, c.mode)) : eligible;
        const count = candidates.filter(c => matches(c, next, today)).length;
        return <label key={option} className={key === 'disponibilidad' ? 'availability' : undefined}>
          <input type="checkbox" checked={key === 'modalidad' ? query.get(key)?.split(',').includes(option) || false : query.get(key) === option}
            onChange={e => {
              if (key !== 'modalidad') return change(key, e.target.checked ? option : '');
              const modes = (query.get(key) || '').split(',').filter(Boolean);
              change(key, (e.target.checked ? [...modes, option] : modes.filter(mode => mode !== option)).join(','));
            }}/>
          {key === 'pais' && flags[option]}{names[option] || option}<span>{count}</span>
        </label>;
      })}
      {!options.length && <p>Sin información</p>}
    </fieldset>;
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
    return <section className="section">
      <div className="section-head">
        <h2>{title}</h2>
        <button onClick={() => searchAll('disponibilidad', filter)}>Ver todos <ArrowRight size={16}/></button>
      </div>
      {items.length ? <div className="program-grid">{cards(items, true)}</div> : <p className="notice">Sin inscripciones abiertas confirmadas.</p>}
    </section>;
  }

  return <div className="catalog">
    {resultView ? <>
      <div className="sticky-search">
        <div className="strip">
          {search}
          <button className="mobile-filter" aria-expanded={showFilters} aria-controls="filters" onClick={() => setShowFilters(!showFilters)}>
            <SlidersHorizontal size={18}/> Filtros
          </button>
          <div className="active-filters flex-wrap" role="group" aria-label="Filtros activos">
          {Object.keys(labels).some(key => query.has(key)) && <span>Filtros activos</span>}
          {Object.entries(labels).map(([key, label]) => {
            const value = query.get(key);
            return value && <button key={key} aria-label={'Quitar ' + label + ': ' + (names[value] || value)}
              onClick={() => change(key, '')}>{names[value] || value}<X size={14}/></button>;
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
              {['min', 'max'].map(key => <input type="number" min="0" key={key} aria-label={labels[key as 'min' | 'max']}
                placeholder={key === 'min' ? 'Desde' : 'Hasta'} value={query.get(key) || ''}
                onChange={e => change(key, e.target.value)}/>)}
            </div>
          </fieldset>
          {field('duration', 'Duración', Object.keys(durations))}
          {field('inst', 'Institución', institutions)}
          {field('tipo', 'Tipo', values(allCourses, 'course_type'))}
          {field('goal', 'Objetivo', ['update'])}
          <button className="mobile-filter primary" onClick={() => setShowFilters(false)}>Ver resultados</button>
        </aside>
        <main>
          <div className="result-header">
            <h1 role="status"><strong>{result.total} {result.total === 1 ? 'programa' : 'programas'}</strong> {result.total === 1 ? 'encontrado' : 'encontrados'}
              {query.get('q') && ' para «' + query.get('q') + '»'}
              {['area','pais','modalidad'].some(key => query.has(key)) && ' en ' + ['area','pais','modalidad'].map(key => query.get(key)).filter(Boolean).join(' · ')}
            </h1>
            <label>Ordenar
              <select value={query.get('sort') || 'relevance'} onChange={e => change('sort', e.target.value)}>
                {Object.entries(orders).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
          </div>
          {loading ? <p className="notice">Cargando programas…</p> : failed && !allCourses.length ?
            <div className="notice">No se pudo cargar el catálogo. <button onClick={() => fetchData().catch(() => setFailed(true))}>Reintentar</button></div> :
            result.total ? <div className="list">{cards(result.items, false)}</div> :
            <div className="notice"><h2>Sin resultados</h2><p>Prueba otro término o retira algún filtro.</p>
              <button onClick={() => searchAll('q','')}>Limpiar todo</button>
            </div>}
          {result.pages > 1 && <nav className="pagination" aria-label="Paginación">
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
            <span><b><BookOpen size={20}/>{allCourses.length}</b>Programas</span>
            <span><b><Globe size={20}/>{countries.length || '—'}</b>Países</span>
            <span><b><Building2 size={20}/>{institutions.length}</b>Instituciones</span>
            <span><b><CheckCircle2 size={20}/>{allCourses.filter(c => c.enrollmentOpen === true).length || '—'}</b>Inscripciones abiertas</span>
          </div>
        </div>
      </section>
      <main className="home-content" id="programas">
        <section className="institutions section" id="instituciones">
          <h2>Instituciones en la plataforma</h2>
          <div>{institutions.map(name => <button key={name} onClick={() => searchAll('inst', name)}>
            <span className="initials" aria-hidden>{name.split(' ').slice(0, 2).map(word => word[0]).join('').toUpperCase()}</span><span><span>{name}</span><small>{allCourses.filter(c => c.institution_name === name).length} programas</small></span>
          </button>)}</div>
        </section>
        {section(sponsored.length ? 'Programas destacados' : 'Programas del catálogo', featured, '')}
        {section('Inscripciones abiertas ahora', open.slice(0, 3), 'open')}
        <section className="section">
          <div className="section-head"><h2>Explorar por país</h2><button onClick={() => searchAll('q','')}>Ver más países <ArrowRight size={16}/></button></div>
          {countries.length ? <div className="program-grid">{countries.map(country => <button className="country" key={country} onClick={() => searchAll('pais', country)}>
            <span className="flag" aria-hidden>{flags[country] || <Globe size={28}/>}</span><span>{country}<small>{allCourses.filter(c => c.country === country).length} programas disponibles</small></span><ChevronRight size={18}/>
          </button>)}</div> : <p className="notice">Países sin confirmar.</p>}
        </section>
        <section id="como-funciona" className="how">
          <BookOpen size={28}/><div><h2>Elige tu próximo programa</h2><p>Compara precios, fechas y contenidos. Consulta los datos de cada programa en su ficha.</p></div>
          <details><summary>Cómo funciona</summary><p>Busca, filtra y selecciona hasta tres programas para compararlos.</p></details>
        </section>
      </main>
    </>}
    {compareList.length > 0 && <div className="compare-bar">
      <span>{compareList.length} programas</span>
      <button onClick={() => setCompareList([])}>Limpiar</button>
      <Link prefetch={false} className="primary" href={'/compare?ids=' + compareList.map(c => c.id).join(',') +
        (resultView ? '&return=' + encodeURIComponent(query.toString()) : '')}>Comparar</Link>
    </div>}
  </div>;
}
