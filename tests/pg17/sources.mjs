import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createDetailWorker} from '../../web/scripts/pages-detalle.mjs';
import {perform,commercialProof} from '../../scripts/certificacion/acciones/routine.mjs';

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

// Clon de sources_lab. Solo el reloj de las lecturas históricas del doble se desplaza.
export async function publicationBank(sql,prepare,step){
  const {servicePage}=await import('../../scripts/certificacion/routine-site.mjs');
  const {project,version}=await import('../../scripts/certificacion/services/https.mjs');
  const {readFileSync}=await import('node:fs');
  const config=JSON.parse(readFileSync(new URL('../../scripts/certificacion/profiles/facts-es.json',import.meta.url)));
  const origin='https://posgrado.utec.edu.pe',url=origin+'/cursos/programa-en-python';
  const hash=s=>createHash('sha256').update(s).digest('hex');
  const [institution,pair]=sql("SELECT institution,encode(pair_hash,'hex') FROM catalogo_privado.routine_source WHERE seed='"+url+"'").split('|');
  const until=Date.now()+3600000;
  const raw=JSON.stringify({mode:'service-016',project,origins:[{institution,pair,origin,since:until-3700000,until}]});
  const scope=hash(raw),manifest={pilot:'016',scope,mode:'free',lease:{pin:'p',version:'v',until,deadline:until,from:until-3700000}};
  const worker=createDetailWorker(manifest,hash(JSON.stringify(manifest)));
  const env={CERT_PERIMETRO:'verificado',CERTIFICACION_MODO:'free',CERT_NUEVA_PERMISO_SHA256:'p',
    CERT_NUEVA_VERSION:'v',CERT_NUEVA_PILOTO:'016',CERT_NUEVA_EDICIONES_SHA256:scope,
    SERVICE_SITE:{page:(offset,pin)=>servicePage({project,version,async query(q,[id,key]){
      const value=JSON.parse(sql("BEGIN; SET LOCAL ROLE sm_cert_site; "+q.replace('$1',"'"+id+"'").replace('$2',"'"+key+"'")+"; COMMIT;"));
      return {rows:[{value}]};
    }},raw,pin,offset)}};
  const view=async n=>{
    const res=await worker.fetch(new Request('https://certificacion.studiamatch.com/catalog/editions?offset=0'),env);
    assert.equal(res.status,200);
    const page=await res.json();
    assert.equal(page.total,n);
    if(n){
      const record=JSON.parse(page.rows[0]);
      assert.equal(record.proof,null);
      assert.equal(record.institution[0],institution);
    }
  };
  const rule={topic:'Programa en Python',reader:{type:'traditional_ssr',format:'facts',config}};
  const permit=`UPDATE routine_source SET enabled=true,spacing=10,daily=2,
    rules=jsonb_build_array((rules->0)||'${JSON.stringify(rule)}'::jsonb),
    until_at=now()+interval '2 hours',publish_until=now()+interval '2 hours' WHERE seed='${url}';`;
  for(const bad of [permit.replaceAll('2 hours','25 hours'),permit.replace('Python','Otro'),permit.replace('daily=2','daily=4')])
    assert.throws(()=>prepare(bad));
  sql("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day',finished=finished-interval '1 day'");
  prepare(permit);
  await view(0);
  const take=(station,run,seq=1)=>step('take',{station,run,seq});
  assert.equal(take('FG3','401'),null);
  const base=take('FG2','402');
  assert.equal(base.url,url);
  assert.equal(base.engine.length,2);
  const fields={...base.rule,name:'Programa en Python',duration:'94 horas lectivas',mode:'Virtual',start:'2099-02-15',price_status:'consultar'};
  delete fields.reader;
  const document='v1:'+hash('contenido');
  const data={fields,document,status:200,hash:hash('base'),enginePin:base.enginePin,
    inference:{used:true,duration:true,mode:false,provider:'cloudflare',model:'llama-3.1-8b-instruct',
      attempts:[{provider:'cloudflare',model:'llama-3.1-8b-instruct',result:'confirmed'}]}};
  const finish=(station,run,job,data)=>step('finish',{station,run,seq:1,job,data});
  assert.throws(()=>finish('FG2','402',base.job,{...data,enginePin:hash('otro')}));
  assert.equal(finish('FG2','402',base.job,data).state,'qualified');
  assert.equal(take('FG2','402',2),null);
  await view(0);
  sql("SELECT pg_sleep(10.1)");
  const m=take('FG3','403');
  assert.equal(m.engine,null);
  assert.deepEqual(m.replay,{document,duration:fields.duration,mode:null});
  assert.equal(finish('FG3','403',m.job,{fields,document,status:200,hash:hash('actual')}).state,'current');
  assert.equal(take('FG3','403',2),null);
  assert.equal(sql("SELECT result->>'policy' FROM catalogo_privado.routine_run WHERE execution='402'"),'quality-011');
  await view(1);
  assert.equal((await worker.fetch(new Request('https://certificacion.studiamatch.com/api/informacion',{method:'POST'}),env)).status,403);
  const catalog=()=>sql("SELECT readings,editable FROM catalogo_privado.routine_catalog WHERE address='"+url+"'");
  assert.equal(catalog(),'2|f');
  prepare("UPDATE routine_source SET enabled=false,publish_until=NULL WHERE seed='"+url+"';");
  await view(0);
  assert.equal(catalog(),'2|f');
  console.log('020 UTEC FG2, FG3, Site y Pages 0/1/0, catálogo y veto de contacto');
}

export async function automaticBank(sql,prepare,step,branch){
  const {servicePage}=await import('../../scripts/certificacion/routine-site.mjs');
  const {project,version}=await import('../../scripts/certificacion/services/https.mjs');
  const {readFileSync}=await import('node:fs');
  const config=JSON.parse(readFileSync(new URL('../../scripts/certificacion/profiles/facts-es.json',import.meta.url)));
  const origin='https://posgrado.utec.edu.pe',url=origin+'/cursos/programa-en-python';
  const hash=s=>createHash('sha256').update(s).digest('hex');
  const [institution,pair]=sql("SELECT institution,encode(pair_hash,'hex') FROM catalogo_privado.routine_source WHERE seed='"+url+"'").split('|');
  const until=Date.now()+3600000;
  const raw=JSON.stringify({mode:'service-021',project,origins:[{institution,pair,origin}]});
  const scope=hash(raw),manifest={empty:true,pilot:'021',scope,mode:'free',lease:{pin:'p',version:'v',until:2,deadline:2,from:1}};
  const worker=createDetailWorker(manifest,hash(JSON.stringify(manifest)));
  const env={CERT_PERIMETRO:'verificado',CERTIFICACION_MODO:'free',CERT_NUEVA_PERMISO_SHA256:'p',
    CERT_NUEVA_VERSION:'v',CERT_NUEVA_PILOTO:'021',CERT_NUEVA_EDICIONES_SHA256:scope,
    SERVICE_SITE:{page:(offset,pin)=>servicePage({project,version,async query(q,[id,key]){
      const value=JSON.parse(sql("BEGIN; SET LOCAL ROLE sm_cert_site; "+q.replace('$1',"'"+id+"'").replace('$2',"'"+key+"'")+"; COMMIT;"));
      return {rows:[{value}]};
    }},raw,pin,offset)}};
  const view=async n=>{
    const res=await worker.fetch(new Request('https://certificacion.studiamatch.com/catalog/editions?offset=0'),env);
    assert.equal(res.status,200);
    const page=await res.json();
    assert.equal(page.total,n);
    const last=await worker.fetch(new Request('https://certificacion.studiamatch.com/catalog/editions?offset='+n),env);
    assert.equal(last.status,200);
    const end=await last.json();
    assert.equal(end.digest,page.digest);
    assert.deepEqual(end.rows,[]);
    if(n){
      const record=JSON.parse(page.rows[0]);
      assert.equal(record.proof,null);
      assert.equal(record.institution[0],institution);
    }
  };
  const rule={authority:'Ensayo',topic:'Programa en Python',reader:{type:'traditional_ssr',format:'facts',config}};
  const permit=`UPDATE routine_source SET enabled=true,spacing=10,daily=2,
    rules=jsonb_build_array((rules->0)||'${JSON.stringify(rule)}'::jsonb),
    until_at=now()+interval '2 hours',publish_until=NULL WHERE seed='${url}';`;
  sql("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day',finished=finished-interval '1 day'");
  prepare(permit);
  await view(0);
  const take=(station,run,seq=1)=>step('take',{station,run,seq});
  assert.equal(take('FG3','401'),null);
  const base=take('FG2','402');
  assert.equal(base.url,url);
  assert.equal(base.engine.length,2);
  const fields={...base.rule,name:'Programa en Python',duration:'94 horas lectivas',mode:'Virtual',start:'2099-02-15',price_status:'consultar'};
  delete fields.reader;
  const document='v1:'+hash('contenido');
  const terms=commercialProof('<script>window.course={"price":100,"enrollmentOpen":true}</script>');
  const data={fields,document,terms,status:200,hash:hash('base'),enginePin:base.enginePin,
    inference:{used:true,duration:true,mode:false,provider:'cloudflare',model:'llama-3.1-8b-instruct',
      attempts:[{provider:'cloudflare',model:'llama-3.1-8b-instruct',result:'confirmed'}]}};
  const finish=(station,run,job,data)=>step('finish',{station,run,seq:1,job,data});
  assert.throws(()=>finish('FG2','402',base.job,{...data,enginePin:hash('otro')}));
  assert.equal(finish('FG2','402',base.job,data).state,'qualified');
  assert.equal(take('FG2','402',2),null);
  await view(1);
  sql("UPDATE catalogo_privado.routine_run SET began=began-interval '9 days',finished=finished-interval '9 days'");
  prepare("UPDATE routine_source SET enabled=false,until_at=now()-interval '1 day' WHERE seed='"+url+"';");
  await view(1);
  prepare(permit);
  assert.equal((await worker.fetch(new Request('https://certificacion.studiamatch.com/api/informacion',{method:'POST'}),env)).status,403);
  const cycle=(station,run,outcome)=>{
    const t=take(station,run);
    assert.equal(t.url,url);
    const answer=finish(station,run,t.job,outcome);
    assert.equal(take(station,run,2),null);
    sql("UPDATE catalogo_privado.routine_run SET began=began-interval '1 day',finished=finished-interval '1 day'");
    return answer.state;
  };
  for(const [n,out] of [{status:503},{status:200,hash:hash('plantilla'),issue:'evidence'}].entries()){
    cycle('FG2','430'+n,out);
    await view(1);
    assert.equal(cycle('FG3','431'+n,out),'hold');
    await view(1);
  }
  assert.equal(cycle('FG2','432',{...data,fields:{...fields,mode:null}}),'review');
  await view(0);
  assert.equal(cycle('FG2','433',data),'qualified');
  await view(1);
  assert.equal(cycle('FG3','404',{status:404}),'hold');
  await view(1);
  assert.equal(cycle('FG3','405',{status:503}),'hold');
  await view(1);
  const observed={fields,document,terms,status:200,hash:hash('distintos bytes')};
  assert.equal(cycle('FG3','406',observed),'current');
  await view(1);
  const noisy={...observed,hash:hash('otros bytes'),document:'v1:'+hash('otro documento')};
  assert.equal(cycle('FG3','415',noisy),'hold');
  await view(1);
  assert.equal(sql("SELECT result->>'state' FROM catalogo_privado.routine_run WHERE execution='415'"),'hold');
  const ordered=commercialProof('<script>window.course={"enrollmentOpen":true,"price":100}</script>');
  assert.equal(ordered,terms);
  assert.equal(cycle('FG3','420',{...noisy,terms:ordered}),'hold');
  await view(1);
  const {models}=await import('../../scripts/certificacion/acciones/flight.mjs');
  const ref=(price,reverse)=>commercialProof('',url,JSON.stringify(['',models(
    '0:["$","main",null,'+(reverse?'{"more":"$2","detail":"$1"}':'{"detail":"$1","more":"$2"}')+']\n'+
    '1:{"price":"$3","enrollmentOpen":true}\n2:"extra"\n3:'+price+'\n')]));
  assert.equal(ref(100,true),terms);
  assert.equal(cycle('FG3','426',{...noisy,terms:ref(100,true)}),'hold');
  await view(1);
  assert.equal(cycle('FG3','427',{...noisy,terms:ref(200,false)}),'hold');
  await view(0);
  assert.equal(cycle('FG2','428',observed),'qualified');
  await view(1);
  const foreign=commercialProof('<html><script>{"price":98}</script></html>');
  assert.equal(foreign,null);
  assert.equal(cycle('FG3','425',{...noisy,terms:foreign}),'hold');
  await view(1);
  assert.equal(cycle('FG3','421',{status:404}),'hold');
  sql("UPDATE catalogo_privado.routine_run SET result=jsonb_set(result,'{since}',to_jsonb(now()-interval '73 hours')) WHERE execution='421'");
  assert.equal(cycle('FG3','422',noisy),'hold');
  assert.equal(sql("SELECT result->'since'='null'::jsonb FROM catalogo_privado.routine_run WHERE execution='422'"),'t');
  assert.equal(cycle('FG3','423',{status:410}),'hold');
  await view(1);
  assert.equal(cycle('FG3','424',observed),'current');
  for(const [run,embed] of [['416','{"price":110,"enrollmentOpen":true}'],['417','{"price":100,"enrollmentOpen":false}']]){
    const changed=commercialProof('<script>window.course='+embed+'</script>');
    assert.notEqual(changed,terms);
    assert.equal(cycle('FG3',run,{...noisy,terms:changed}),'hold');
    await view(0);
    assert.equal(cycle('FG2',run+'1',observed),'qualified');
    await view(1);
  }
  assert.equal(cycle('FG3','418',{...noisy,fields:{...fields,mode:null}}),'hold');
  await view(0);
  assert.equal(cycle('FG2','419',observed),'qualified');
  await view(1);
  console.log('021 documento inconcluso visible, oferta, matrícula y pérdida de calidad privadas');
  await branch(async()=>{
    assert.equal(cycle('FG3','409',{status:410}),'hold');
    await view(1);
    sql("UPDATE catalogo_privado.routine_run SET result=jsonb_set(result,'{since}',to_jsonb(now()-interval '73 hours')) WHERE station='FG3' AND execution='409'");
    assert.equal(cycle('FG3','410',{status:503}),'hold');
    await view(1);
    assert.equal(cycle('FG3','411',{status:404}),'retired');
    await view(0);
    assert.equal(cycle('FG2','412',observed),'qualified');
    await view(0);
    console.log('021 baja confirmada tras 72 h, sin reaparición');
  });
  assert.equal(cycle('FG3','407',{...observed,fields:{...fields,start:'2099-02-16'}}),'date_changed');
  await view(0);
  assert.equal(cycle('FG2','408',{...observed,fields:{...fields,mode:null}}),'review');
  await view(0);
  console.log('021 publicación inmediata y vigencia editorial');
  return async veto=>{
    if(veto)assert.equal(cycle('FG2','413',observed),'qualified');
    else assert.equal(cycle('FG3','414',{...observed,fields:{...fields,mode:null}}),'current');
    await view(veto?0:1);
  };
}
