'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {spawnSync} = require('node:child_process');
const {chromium} = require('playwright-core');

const chrome = '/opt/google/chrome/chrome';
const out = path.resolve(__dirname,'../../web/out');
const emit = (type,data) => console.log(JSON.stringify({type,...data}));
const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const origin = 'http://studiamatch.invalid';
const {api, courses, institution, category, endpoints, lookup} = require('./datos.cjs');
const detail = c => '/courses/' + institution.slug + '/' + c.slug + '/';
const pages = ['/', '/courses/', '/compare/', '/terminos/', '/privacidad/', ...courses.map(detail)];
const assets = new Map();
const observations = {errors:[],warnings:0,failed:[],blocked:[],head:[],responses:[],documents:[]};
let phase = 'preflight';

function preflight(manifest,profile) {
  assert.ok(process.getuid() > 0);
  assert.equal(process.env.NODE_OPTIONS,undefined);
  assert.deepEqual(fs.readdirSync(profile),[]);
  assert.equal(require('playwright-core/package.json').version,'1.63.0');
  for (const [relative,sha] of Object.entries(manifest)) {
    assert.ok(!relative.split('/').some(part=>['','.','..','admin'].includes(part)));
    assert.match(sha,/^[a-f0-9]{64}$/);
    const bytes = fs.readFileSync(path.join(out,relative));
    assert.equal(digest(bytes),sha,relative);
    assets.set('/'+relative,bytes);
  }
  for (const route of pages) assert.ok(assets.has(route+'index.html'),route);
  for (const c of courses) {
    assert.ok(assets.get('/index.html').includes(c.id));
    assert.ok(assets.get(detail(c)+'index.html').includes(c.name));
  }
  emit('preflight',{uid:process.getuid(),profile:'empty',assets:assets.size,node:process.version});
}

async function verifySandbox(context,profile,executable = chrome) {
  const page = context.pages()[0] || await context.newPage();
  await page.goto('chrome://sandbox/',{timeout:5000});
  const text = await page.locator('body').innerText({timeout:5000});
  const flags = {
    pid:/PID namespaces?\s+Yes/i.test(text),
    network:/Network namespaces?\s+Yes/i.test(text),
    seccomp:/Seccomp-BPF sandbox\s+Yes/i.test(text),
    protected:/adequately sandboxed/i.test(text) && !/not adequately sandboxed/i.test(text)
  };
  const processes = fs.readdirSync('/proc').filter(x=>/^\d+$/.test(x));
  const chromiumArgs = [];
  for (const pid of processes) {
    try {
      const proc = '/proc/'+pid;
      if (fs.statSync(proc).uid !== process.getuid()) continue;
      const args = fs.readFileSync(proc+'/cmdline','utf8').split('\0');
      if (args[0]===executable && args.includes('--user-data-dir='+profile)) chromiumArgs.push(args);
    } catch (error) {
      if (error.code!=='ENOENT' && error.code!=='EACCES') throw error;
    }
  }
  const protectedArgs = chromiumArgs.length>0 && !chromiumArgs.some(args=>args.some(arg=>/^(--no-sandbox|--disable-.*sandbox|--disable-web-security)(=|$)/.test(arg)));
  emit('sandbox',{...flags,protectedArgs,version:context.browser()?.version() || await page.evaluate(()=>navigator.userAgent.split('Chrome/')[1]?.split(' ')[0])});
  assert.ok(Object.values(flags).every(Boolean) && protectedArgs);
  await page.close();
}

function resource(url) {
  if (url.origin !== origin) return;
  let file = decodeURIComponent(url.pathname);
  if (pages.includes(file+'/')) file += '/';
  if (pages.includes(file)) file += 'index.html';
  if (!assets.has(file)) return;
  const pageFile = pages.some(p=>file.startsWith(p) &&
    /^(?:index\.(?:html|txt)|__next\.[^/]+\.txt)$/.test(file.slice(p.length)));
  const inter = ['/fonts/Inter-Regular.otf','/fonts/Inter-Medium.otf','/fonts/Inter-SemiBold.otf'];
  if (!pageFile && !file.startsWith('/_next/static/') && file !== '/favicon.ico' && !inter.includes(file)) return;
  const type = {'.html':'text/html; charset=utf-8','.js':'application/javascript','.css':'text/css',
    '.otf':'font/otf','.woff2':'font/woff2','.txt':'text/x-component','.ico':'image/x-icon','.png':'image/png',
    '.svg':'image/svg+xml'}[path.extname(file)];
  if (type) return {file,type};
}

function classify(url) {
  if (url.origin === origin || url.origin === api) return url.pathname;
  return 'outside-scope';
}

async function intercept(route) {
  const request = route.request();
  const url = new URL(request.url());
  const key = classify(url);
  const method = request.method();
  if (url.origin===api && endpoints.includes(key)) {
    const headers = {'access-control-allow-origin':origin,'access-control-allow-headers':'apikey, prefer','access-control-expose-headers':'content-range',
      'access-control-allow-methods':'GET, OPTIONS'};
    if (method==='OPTIONS') {
      const requested = request.headers();
      if (requested['access-control-request-method']==='GET' &&
          ['apikey','apikey,prefer'].includes(requested['access-control-request-headers']?.toLowerCase().replaceAll(' ',''))) {
        return route.fulfill({status:204,headers});
      }
    }
    const data = method==='GET' && lookup(url);
    if (data) {
      headers['content-range']=data.rows.length ? '0-'+(data.rows.length-1)+'/'+data.rows.length : '*/0';
      // PostgREST returns only the explicit projection requested by the browser.
      const fields = url.searchParams.get('select').split(',');
      const rows = data.rows.map(row => Object.fromEntries(fields.map(field => {
        assert.ok(Object.hasOwn(row, field), field);
        return [field,row[field]];
      })));
      observations.responses.push({phase,kind:data.kind,ids:data.rows.map(c=>c.id),
        filter:url.searchParams.get('id')});
      return route.fulfill({status:200,headers,contentType:'application/json',body:JSON.stringify(rows)});
    }
  }
  const asset = resource(url);
  if (asset && (method==='GET' || method==='HEAD')) {
    const {file,type} = asset;
    if (method==='HEAD') {
      observations.head.push({phase,file});
      return route.fulfill({status:200,contentType:type,body:''});
    }
    if (type.startsWith('text/html')) observations.documents.push(file);
    return route.fulfill({status:200,contentType:type,body:assets.get(file)});
  }
  observations.blocked.push({phase,method,key});
  return route.abort('blockedbyclient');
}

function observe(page) {
  page.on('console',msg=>{
    if (msg.type()==='warning') observations.warnings++;
    if (msg.type()==='error') {
      const text=msg.text();
      const category=/hydration|hydrated|React error #/i.test(text)?'react':/loading resource|Failed to load/i.test(text)?'resource':/Error cargando datos/i.test(text)?'catalog':'other';
      observations.errors.push({phase,category});
    }
  });
  page.on('pageerror',err=>observations.errors.push({phase,category:'pageerror',name:err.name}));
  page.on('requestfailed',req=>observations.failed.push({phase,key:classify(new URL(req.url())),cause:req.failure()?.errorText}));
}

async function home(page) {
  await page.waitForURL(origin+'/');
  await page.waitForFunction(ids=>{
    const cached = JSON.parse(localStorage.getItem('StudIAMatch_courses_cache') || 'null');
    return cached?.data?.length===ids.length && ids.every(id=>cached.data.some(c=>c.id===id));
  },courses.map(c=>c.id));
  const links = [];
  for (const c of courses) {
    const link = page.getByRole('link',{name:c.name,exact:true});
    await link.waitFor({state:'visible'});
    const card = page.locator('article').filter({has:link});
    const secondary = card.getByRole('link',{name:'Ver detalle',exact:true});
    assert.equal(await link.getAttribute('href'),detail(c));
    assert.equal(await secondary.getAttribute('href'),detail(c));
    links.push(link);
  }
  assert.ok(await page.getByText(institution.name,{exact:true}).first().isVisible());
  emit('state',{phase,path:'/',courses:courses.map(c=>c.name)});
  return links;
}

async function checkAreaSearch(page) {
  const input = page.getByRole('searchbox', {name:'Buscar programas'});
  const area = page.getByRole('group', {name:'Área'}).getByRole('checkbox');
  const active = page.getByRole('group', {name:'Filtros activos'});
  const term = 'Dátos';
  async function expectResults(q, selected) {
    await page.waitForURL(url => url.origin === origin && url.pathname === '/' &&
      url.searchParams.get('vista') === 'resultados' && url.searchParams.get('q') === q &&
      url.searchParams.get('area') === (selected ? category.name : null));
    const expected = q ? [courses[1].name] : courses.map(c => c.name);
    await page.locator('.result-header h1').getByText(expected.length + (q ? ' programa' : ' programas'), {exact:true}).waitFor();
    assert.equal(await input.inputValue(), q || '');
    assert.equal(await area.isChecked(), selected);
    assert.deepEqual((await page.locator('article h3 a').allTextContents()).sort(), expected.sort());
    assert.equal(await active.locator('button[aria-label]').count(), Number(!!q) + Number(selected));
  }

  await input.fill(term);
  await page.locator('.areas').getByRole('button', {name:category.name, exact:true}).click();
  await expectResults(term, true);
  await active.getByRole('button', {name:'Quitar Área: ' + category.name}).click();
  await expectResults(term, false);
  await active.getByRole('button', {name:'Quitar Búsqueda: ' + term}).click();
  await expectResults(null, false);
  await input.fill(term);
  await area.check();
  await expectResults(term, true);
  await active.getByRole('button', {name:'Limpiar todo'}).click();
  await expectResults(null, false);
  await page.goBack();
  await expectResults(term, true);
  await page.goForward();
  await expectResults(null, false);
  await input.fill(term);
  await area.check();
  await expectResults(term, true);
  const filtered = page.url();
  await page.reload({waitUntil:'domcontentloaded'});
  await expectResults(term, true);
  const link = page.locator('article').getByRole('link', {name:courses[1].name, exact:true});
  await visit(page, courses[1], link, async () => {
    await page.waitForURL(filtered);
    await expectResults(term, true);
    await active.getByRole('button', {name:'Quitar Área: ' + category.name, exact:true}).waitFor();
    await active.getByRole('button', {name:'Quitar Búsqueda: ' + term, exact:true}).waitFor();
  });
  await page.getByRole('link', {name:'StudIAMatch', exact:true}).click();
  emit('state', {phase, area:category.name, history:'back-forward'});
}

async function visit(page,c,link,restore=home) {
  phase='detail:'+c.slug;
  await link.click();
  await page.waitForURL(origin+detail(c));
  const heading = page.getByRole('heading',{level:1,name:c.name,exact:true});
  await heading.waitFor({state:'visible'});
  assert.equal(await page.title(),c.name+' - '+institution.name+' | StudIAMatch');
  assert.ok(await page.getByText(institution.name,{exact:true}).first().isVisible());
  assert.ok(!await page.getByText('Ruta de programa no válida',{exact:false}).isVisible());
  emit('state',{phase,path:detail(c),title:await page.title()});
  phase='back:'+c.slug;
  await page.goBack({waitUntil:'domcontentloaded'});
  return restore(page);
}

async function comparison(page,selected,action) {
  const ids = selected.map(c=>c.id);
  const filter = 'in.('+ids.join(',')+')';
  const [response] = await Promise.all([
    page.waitForResponse(r=>{
      const url = new URL(r.url());
      return url.origin===api && url.pathname==='/rest/v1/courses_public_effective' &&
        r.request().method()==='GET' && url.searchParams.get('id')===filter;
    }),
    action()
  ]);
  assert.equal(response.status(),200);
  await page.waitForURL(url=>url.origin===origin && url.pathname.replace(/\/$/,'')==='/compare' &&
    url.searchParams.get('ids')===ids.join(','));
  await page.getByText(ids.length===1 ? '1 programa seleccionado' : ids.length+' programas seleccionados',{exact:true}).waitFor({state:'visible'});
  const headings = page.locator('main h2');
  assert.deepEqual((await headings.allTextContents()).sort(),selected.map(c=>c.name).sort());
  assert.equal(await page.getByTitle('Retirar de la comparativa').count(),ids.length);
  assert.ok(observations.responses.some(r=>r.kind==='compare' && r.filter===filter &&
    r.ids.join(',')===ids.join(',')),filter);
  emit('state',{phase,path:new URL(page.url()).pathname,ids,names:selected.map(c=>c.name)});
}

async function remove(page,course) {
  const heading = page.getByRole('heading',{level:2,name:course.name,exact:true});
  const cards = page.getByTitle('Retirar de la comparativa').locator('..');
  await cards.filter({has:heading}).getByTitle('Retirar de la comparativa').click();
}

function chromeVersion(profile) {
  const dir = fs.mkdtempSync(path.join(path.dirname(profile),'chrome-version-'));
  try {
    const result = spawnSync(chrome,['--version'],{
      cwd:dir, env:{PATH:'/usr/bin:/bin', HOME:dir, TMPDIR:dir, XDG_CONFIG_HOME:dir, XDG_CACHE_HOME:dir},
      encoding:'utf8', stdio:['ignore','pipe','ignore'], timeout:2000, maxBuffer:4096
    });
    if (result.status !== 0) return null;
    return result.stdout.trim().match(/^Google Chrome (\d+\.\d+\.\d+\.\d+)$/)?.[1] ?? null;
  } finally {
    fs.rmSync(dir,{recursive:true,force:true});
  }
}

async function run(manifest,profile) {
  preflight(manifest,profile);
  phase='launch';
  let version = null;
  try {
    version = chromeVersion(profile);
  } catch {
    // Version diagnostics must not prevent the actual launch.
  }
  let context;
  const started = process.hrtime.bigint();
  try {
    context=await chromium.launchPersistentContext(profile,{
      executablePath:chrome,headless:true,chromiumSandbox:true,
      viewport:{width:1366,height:900},locale:'es-PE',timezoneId:'UTC',
      serviceWorkers:'block',acceptDownloads:false,timeout:60000
    });
  } finally {
    const elapsedMs = Math.round(Number(process.hrtime.bigint() - started) / 1e6);
    emit('launch',{version,elapsedMs,ok:Boolean(context)});
  }
  try {
    phase='sandbox';
    await verifySandbox(context,profile);
    await context.route('**/*',intercept);
    const page=await context.newPage();
    observe(page);
    page.setDefaultTimeout(7500);
    phase='home';
    const [catalog] = await Promise.all([
      page.waitForResponse(r=>{
        const url = new URL(r.url());
        return url.origin===api && url.pathname==='/rest/v1/courses_public_effective' &&
          r.request().method()==='GET' && url.searchParams.get('order')==='created_at.desc';
      }),
      page.goto(origin+'/',{waitUntil:'domcontentloaded'})
    ]);
    assert.equal(catalog.status(),200);
    let links = await home(page);
    phase='search';
    await page.getByRole('searchbox',{name:'Buscar programas'}).fill(courses[0].name);
    await page.getByRole('button',{name:'Buscar programas',exact:true}).click();
    await page.waitForURL(url=>url.origin===origin && url.pathname==='/' &&
      url.searchParams.get('vista')==='resultados' && url.searchParams.get('q')===courses[0].name);
    await page.locator('article').getByRole('link',{name:courses[0].name,exact:true}).waitFor();
    assert.equal(await page.locator('article').count(),1);
    await page.goBack();
    phase='back:search';
    links = await home(page);
    phase='ca8:area';
    await checkAreaSearch(page);
    links = await home(page);
    for (const [i,c] of courses.entries()) links = await visit(page,c,links[i]);

    phase='select';
    for (const [i,link] of links.entries()) {
      await page.locator('article').filter({has:link}).getByTitle('Agregar a comparativa').click();
      await page.locator('.compare-bar').getByText(i===0 ? '1 programa' : (i+1)+' programas',{exact:true}).waitFor({state:'visible'});
    }
    const compare = page.locator('a[href*="ids="]').filter({hasText:'Comparar'});
    assert.equal(new URL(await compare.getAttribute('href'),origin).searchParams.get('ids'),
                 courses.map(c=>c.id).join(','));
    phase='comparison';
    await comparison(page,courses,()=>compare.click());
    phase='remove-first';
    await comparison(page,[courses[1]],()=>remove(page,courses[0]));
    phase='remove-last';
    await remove(page,courses[1]);
    await page.waitForURL(url => url.origin === origin && url.pathname.replace(/\/$/,'') === '/compare' &&
      url.searchParams.get('ids') === '');
    await page.getByText('Programa retirado de la comparativa.', {exact:true}).waitFor();
    await page.getByRole('link', {name:'Volver a la búsqueda', exact:true}).click();
    phase='return';
    await home(page);
    await page.getByText('Limpiar',{exact:true}).waitFor({state:'hidden'});
    assert.deepEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('StudIAMatch_compare_list'))),[]);
    for (const c of courses) {
      assert.ok(observations.responses.some(r=>r.kind==='detail' && r.ids.join()===c.id));
    }
    assert.deepEqual(observations.blocked,[]);
    assert.deepEqual(observations.errors,[]);
    assert.deepEqual(observations.failed,[]);
    emit('finish',{navigation:'complete'});
  } finally {
    await context.close();
    emit('observations',observations);
  }
}
module.exports = {run,verifySandbox};
