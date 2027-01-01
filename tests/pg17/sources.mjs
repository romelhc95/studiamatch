import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createDetailWorker} from '../../web/scripts/pages-detalle.mjs';
import {perform} from '../../scripts/certificacion/acciones/routine.mjs';

export async function sourcesBank(sql,prepare,step){
  const origin='https://certificacion.studiamatch.com',directory=origin+'/piloto/instituciones.json';
  const manifest={mode:'free',lease:{from:1,deadline:3,until:4,pin:'test',version:'1'}};
  const env={CERT_PERIMETRO:'verificado',CERTIFICACION_MODO:'free',CERT_NUEVA_PERMISO_SHA256:'test',CERT_NUEVA_VERSION:'1'};
  const pin=createHash('sha256').update(JSON.stringify(manifest)).digest('hex');
  const get=(url,opts,at=2)=>createDetailWorker(manifest,pin,()=>at).fetch(new Request(url),opts);
  for(const [url,config,t] of [[directory,{...env,CERTIFICACION_MODO:'pro'}],[directory,env,3],
    [directory+'?x',env],[directory.replace('certificacion.studiamatch.com','studiamatch-certificacion-git.pages.dev'),env]])
    assert.notEqual((await get(url,config,t)).status,200);
  const response=await get(directory,env);
  assert.equal(response.status,200);
  const list=await response.json();
  assert.deepEqual(list.itemListElement.map(x=>[x.name,new URL(x.url).origin]),[['DMC','https://dmc.pe'],
    ['DataPath','https://www.datapath.ai'],['UTEC','https://posgrado.utec.edu.pe']]);
  const idx='https://dmc.pe/categoria-producto/cursos',dmc='https://dmc.pe/producto/curso-mlops-llmops';
  const dp='https://www.datapath.ai/rutas/bootcamp-data-engineer',py='https://posgrado.utec.edu.pe/cursos/programa-en-python';
  const check=()=>sql("SELECT md5(jsonb_agg(to_jsonb(p)||to_jsonb(i) ORDER BY i.id)::text) FROM catalogo_privado.institution_profiles p JOIN catalogo_privado.institutions i ON i.id=p.institution_id");
  const before=check();
  prepare(`INSERT INTO routine_source(origin,seed,directory,rules,enabled,until_at,daily,spacing)
    VALUES('${origin}','${directory}',true,'[]',true,now()+interval '24 hours',2,2);
    INSERT INTO routine_source(origin,seed,directory,institution,rules,enabled,until_at,daily,spacing,pair_hash)
    SELECT o,x.seed,false,i.id,jsonb_build_array(jsonb_build_object('institution',i.id,'url',x.url,'slug','qa-'||i.slug,
      'category_name',x.category,'category',gen_random_uuid(),'course',gen_random_uuid(),'edition','1','zone','America/Lima')),
      true,now()+interval '24 hours',3,2,sha256(convert_to(jsonb_build_array(to_jsonb(i)-'is_active',to_jsonb(p)-'is_active')::text,'UTF8'))
    FROM institutions i JOIN institution_profiles p ON p.institution_id=i.id
    JOIN (VALUES ('https://dmc.pe','${idx}','${dmc}','Inteligencia artificial'),
      ('https://www.datapath.ai','${dp}','${dp}','Ingeniería de datos'),
      ('https://posgrado.utec.edu.pe','${py}','${py}','Programación')) x(o,seed,url,category) ON i.website_url=o||'/';`);
  const fg1=async run=>{
    const result=await perform({step},'FG1',run,async url=>{
      assert.equal(url,directory);
      return Object.defineProperty(Response.json(list),'url',{value:url});
    });
    assert.equal(result.state,'recorded');
    assert.equal(step('take',{station:'FG1',run,seq:2}),null);
  };
  const count=()=>sql('SELECT count(*) FROM catalogo_privado.fg1_institution_candidate');
  const pause=()=>sql('SELECT pg_sleep(2.05)');
  await fg1('101');assert.equal(count(),'0');
  list.itemListElement.push({'@type':'EducationalOrganization',name:'Ensayo',url:'https://nueva.invalid/'});
  pause();await fg1('102');assert.equal(count(),'1');
  const visits=[];
  for(const run of ['201','202','203','301']){
    const station=run==='301'?'FG3':'FG2';
    for(let seq=1;seq<=4;seq++){
      const a={station,run,seq},task=step('take',a);
      if(!task)break;
      const {job,rule,url,profile}=task;
      assert.equal(profile.seed_urls.filter(u=>u===(url===dmc?idx:url)).length,1);
      assert.ok(!profile.seed_urls.includes(idx+'/'));
      const data={status:200,hash:'a'.repeat(64)};
      if(url===dp){
        data.document='v1:'+'c'.repeat(64);
        if(station==='FG3')data.hash='b'.repeat(64);
      }
      if(url===idx)data.links=[dmc];
      else data.fields={...rule,name:'Ensayo',mode:url===dmc?null:'Virtual',duration:'4 horas',start:'2080-01-01',price_status:'consultar'};
      const receipt=step('finish',{...a,job,data});
      assert.equal(receipt.state,url===idx?'recorded':url===dmc?'review':station==='FG3'?'current':'qualified');
      visits.push([station,url].join(' '));
      if(url===idx)pause();
    }
    if(run==='203')pause();
  }
  assert.deepEqual(visits.sort(),[...[idx,dmc,dp,py].map(u=>'FG2 '+u),'FG3 '+dp,'FG3 '+py].sort());
  assert.equal(sql("SELECT count(*) FROM catalogo_privado.routine_run WHERE result?'approval'"),'0');
  assert.equal(sql('SELECT count(*) FROM catalogo_privado.flow_control WHERE last_slot IS NOT NULL'),'0');
  assert.equal(sql("SELECT count(*) FROM catalogo_privado.routine_source WHERE publish_until IS NOT NULL"),'0');
  assert.equal(sql("SELECT count(*) FROM catalogo_privado.routine_source x JOIN catalogo_privado.institution_profiles p ON p.institution_id=x.institution JOIN catalogo_privado.institutions i ON i.id=p.institution_id WHERE x.origin='https://dmc.pe' AND catalogo_privado.routine_seeds(x,i.slug,p.site_type,p.seed_urls||p.seed_urls) ? x.seed"),'0');
  assert.equal(sql(`SELECT editable FROM catalogo_privado.routine_catalog WHERE address='${dp}'`),'t');
  assert.equal(sql(`WITH sample AS (
    SELECT b.result x,m.result y FROM catalogo_privado.routine_run b JOIN catalogo_privado.routine_run m USING(source,address)
    WHERE b.address='${dp}' AND b.station='FG2' AND m.station='FG3')
    SELECT x->>'hash'<>y->>'hash' AND catalogo_privado.routine_match(x,y)
      AND NOT catalogo_privado.routine_match(x-'document',y)
      AND NOT catalogo_privado.routine_match(x,y-'document')
      AND NOT catalogo_privado.routine_match(x,y||'{"document":"v2:otro"}')
      AND NOT catalogo_privado.routine_match(x,jsonb_set(y,'{fields,edition}','"2"'))
      AND NOT catalogo_privado.routine_match(x,y||'{"issue":"evidence"}')
      AND NOT catalogo_privado.routine_match(x-'document',y-'document') FROM sample`),'t');
  prepare('UPDATE routine_source SET enabled=false;');
  assert.equal(sql(`SELECT editable FROM catalogo_privado.routine_catalog WHERE address='${dp}'`),'f');
  console.log('019 DataPath equivalente, históricos, edición, cierre y aislamiento');
  assert.equal(step('take',{station:'FG2',run:'204'}),null);
  assert.equal(check(),before);
  console.log('017 FG1 3 conocidas y 1 sintética, FG2 tres turnos, FG3 privado dos, sin publicación');
}
