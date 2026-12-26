import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { validate, readCatalog, verifyExport, publish } from '../../web/scripts/certificacion.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const key = 'sb_publishable_' + 't'.repeat(24);
const commit = '01'.repeat(20);
const free = 'https://aqrldlmlszjtgpqiegaa.supabase.co';
const projectId = '84be2b4d-63f6-4ea7-bd09-9f9dc0e21871';
const domain = 'studiamatch-certificacion.pages.dev';
const host = 'certificacion.studiamatch.com';
const fields = readFileSync(new URL('../../web/src/lib/supabase.ts',import.meta.url),'utf8')
  .match(/COURSE_PUBLIC_FIELDS = '([^']+)'/)[1].split(',');
const course = { ...Object.fromEntries(fields.map(k=>[k,null])), id:'curso-a', name:'Prueba A', slug:'a',
  price_pen:200, institution_id:'i', category_id:'c', url:'https://example.invalid/a' };
const institution = { id:'i',name:'Prueba',slug:'centro' };
const category = { id:'c',name:'Área' };
const source = [[course],[institution],[category]];
const snapshot = sha(JSON.stringify(source,(_, item)=>item && typeof item==='object' && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a],[b])=>a.localeCompare(b,'en'))) : item));
const env = {
  GITHUB_SHA:commit, GITHUB_REPOSITORY:'romelhc95/studiamatch', GITHUB_REPOSITORY_ID:'1510608913',
  GITHUB_REF:'refs/heads/develop', GITHUB_REF_PROTECTED:'true', GITHUB_EVENT_NAME:'push',
  STUDIAMATCH_BUILD_TARGET:'certificacion', STUDIAMATCH_BUILD_COMMIT:commit,
  NEXT_PUBLIC_CERTIFICACION:'true',NEXT_PUBLIC_SUPABASE_URL:free,NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY:key,
  CERT_FREE_KEY_SHA256:sha(key),CERT_CATALOGO_SHA256:snapshot,CERT_PERIMETRO:'verificado',
  CERT_HASTA:'2099-12-31T00:00:00Z',CF_ACCOUNT_ID:'a'.repeat(32),CF_API_TOKEN:'simulado',
  CF_ACCESS_CLIENT_ID:'id-simulado',CF_ACCESS_CLIENT_SECRET:'valor-simulado',
};
const robots = '<meta name="robots" content="noindex"><meta name="robots" content="noindex, nofollow">';
const headers = '/*\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: private, no-store\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: no-referrer\n';
const route = 'courses/centro/a/index.html';
const html = robots + 'Entorno de pruebas certificacion-' + commit + '- curso-a';
const detail = robots + '<script type="application/ld+json">' + JSON.stringify({
  '@type':'Course',name:course.name,provider:{name:institution.name},url:course.url,offers:{price:200},
}) + '</script>';
const output = new Map([['index.html',Buffer.from(html)],[route,Buffer.from(detail)],['_headers',Buffer.from(headers)]]);
function provider(options = {}) {
  const calls = [];
  const prior = { id:'b'.repeat(32),environment:'production',deployment_trigger:{metadata:{branch:'certificacion'}} };
  const next = { ...prior, id:'12345678-1234-1234-1234-123456789abc', project_id:projectId,
    deployment_trigger:{metadata:{branch:'certificacion',commit_hash:commit}}, latest_stage:{status:'success'},
    url:'https://12345678.'+domain };
  let deployed = false, uploaded = false;
  const send = async (url, init) => {
    const { pathname, origin } = new URL(url);
    calls.push(pathname);
    const json = (data, headers = {}) => ({ status:200, url, headers:new Headers(headers),json:async()=>data });
    if (origin==='https://api.github.com') {
      return json({name:'develop',protected:true,commit:{sha:options.stale ? 'f'.repeat(40) : commit}});
    }
    if (origin===free) {
      assert.equal(init.headers.apikey,key);
      assert.equal(init.redirect,'error');
      const data = structuredClone(source[['courses_public_effective','institutions','categories'].indexOf(pathname.split('/').at(-1))]);
      if (options.changed && pathname.endsWith('effective')) data[0].price_pen++;
      if (options.duplicate) data.push(data[0]);
      if (options.unlinked && pathname.endsWith('institutions')) data[0].id='other';
      if (options.extra) data[0].other=1;
      return json(data,{'content-range':options.partial?'0-0/2':'0-'+(data.length-1)+'/'+data.length});
    }
    if ([host,domain,'12345678.'+domain].includes(new URL(url).hostname)) {
      if (!init.headers) return {status:options.public?200:403};
      if (!deployed && options.access) return {status:403};
      const bytes=output.get(pathname==='/'?'index.html':route);
      return { ...json({}, {'cache-control':options.cached?'public':'private, no-store',
        'x-robots-tag':options.index?'index':'noindex, nofollow'}),arrayBuffer:async()=>bytes };
    }
    assert.equal(origin,'https://api.cloudflare.com');
    const ok=result=>json({success:true,errors:[],result});
    if (pathname.endsWith('/projects/studiamatch-certificacion')) return ok({
      id:options.foreign?'wrong':projectId,name:'studiamatch-certificacion',subdomain:domain,
      production_branch:options.branch?'main':'certificacion',domains:[host,domain],source:null,
      canonical_deployment:deployed?next:prior,
    });
    if (pathname.endsWith('/upload-token')) return ok({jwt:'simulado'});
    if (pathname.endsWith('/check-missing')) return ok(uploaded?[]:JSON.parse(init.body).hashes);
    if (pathname.endsWith('/upload')) {
      assert.ok(JSON.parse(init.body).every(asset=>asset.base64&&asset.key.length===32));
      uploaded=true;
      return ok([]);
    }
    if (pathname.endsWith('/upsert-hashes')) return ok([]);
    if (pathname.endsWith('/deployments')) {
      assert.equal(init.body.get('branch'),'certificacion');
      assert.equal(init.body.get('commit_hash'),commit);
      assert.deepEqual(Object.keys(JSON.parse(init.body.get('manifest'))),['/index.html','/'+route]);
      assert.equal(await init.body.get('_headers').text(),headers);
      deployed=true;
      return ok(next);
    }
    if (pathname.endsWith('/deployments/'+next.id)) return ok(next);
    assert.fail('Ruta imprevista');
  };
  return {send,calls};
}

test('solo develop protegido y Free con referencias vigentes',()=>{
  validate(env);
  for (const change of [{GITHUB_REF:'refs/heads/main'},{GITHUB_EVENT_NAME:'pull_request'},
    {GITHUB_REPOSITORY_ID:'0'},{GITHUB_REF_PROTECTED:'false'},{STUDIAMATCH_BUILD_COMMIT:'a'.repeat(40)},
    {CERT_PERIMETRO:''},{CERT_HASTA:'2020-01-01T00:00:00Z'},{NEXT_PUBLIC_SUPABASE_URL:'https://otro.invalid'},
    {NODE_OPTIONS:'--require=mock'},{CERT_FREE_KEY_SHA256:'x'},{NEXT_PUBLIC_H3_MOCK_URL:'http://localhost'}])
    assert.throws(()=>validate({...env,...change}));
});

test('lectura anónima completa y frenos',async()=>{
  const catalog=await readCatalog(env,provider().send);
  assert.deepEqual([...catalog.routes.keys()],[route]);
  for (const option of ['stale','duplicate','unlinked','partial','extra','changed'])
    await assert.rejects(readCatalog(env,provider({[option]:true}).send));
});

test('HTML, hidratación, rutas y cabeceras',async t=>{
  const folder=mkdtempSync(join(tmpdir(),'cert-'));
  t.after(()=>rmSync(folder,{recursive:true,force:true}));
  const catalog=await readCatalog(env,provider().send);
  const check=()=>verifyExport(folder,catalog,commit);
  const content={ ...Object.fromEntries(output), 'index.txt':'6:'+JSON.stringify(['$','x',null,{children:
    ['$','x',null,{initialCourses:[{...course,institution_slug:'centro',institution_name:'Prueba',category:'Área'}]}]}]) };
  for (const page of ['compare','courses','terminos','privacidad','404','_not-found']) content[page+'/index.html']=robots;
  content['404.html']=robots;
  for (const [file,bytes] of Object.entries(content)) {
    mkdirSync(dirname(join(folder,file)),{recursive:true});
    writeFileSync(join(folder,file),bytes);
  }
  check();
  for (const [file,bytes] of [['index.html',html+'<link rel="canonical" href="/">'],['index.html',html+'sb_publishable_test'],
    ['index.html',html.replace('noindex','index')],['_headers','cache'],[route,detail.replace('Prueba A','Otra')],
    ['index.txt',content['index.txt'].replace('200','201')]]) {
    writeFileSync(join(folder,file),bytes);
    assert.throws(check);
    writeFileSync(join(folder,file),content[file]);
  }
  writeFileSync(join(folder,'otro.html'),robots);
  assert.throws(check);
});

test('Direct Upload único y verificación posterior',async()=>{
  const {send,calls}=provider();
  await publish(env,send,output,snapshot);
  assert.equal(calls.filter(p=>p.endsWith('/deployments')).length,1);
});

test('cierres antes de desplegar y rechazo posterior sin reenvío',async()=>{
  for (const flag of ['public','foreign','branch','changed','stale','cached','index','access']) {
    const {send,calls}=provider({[flag]:true});
    await assert.rejects(publish(env,send,output,snapshot));
    assert.equal(calls.filter(p=>p.endsWith('/deployments')).length,['cached','index'].includes(flag)?1:0);
  }
});
