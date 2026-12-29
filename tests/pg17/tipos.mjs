// Copia PG17 del corte sin eventos. Operador postgres ordinario y grupos de 008
// sin LOGIN. Solo el arranque local selecciona esos grupos, como en journey.mjs.
import assert from 'node:assert/strict';
import {randomUUID as uuid} from 'node:crypto';
import {spawn,execFileSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFileSync} from 'node:fs';
import {pilotSQL} from '../../db/free-nueva/conciliar.mjs';
import {dmc} from '../../scripts/certificacion/dmc.mjs';

const bin='/usr/lib/postgresql/17/bin/',db='types_lab';
const flags=['-w','-U','supabase_admin'];
const args=['-X','-qAt','-w','-v','ON_ERROR_STOP=1','-d',db,'-U'];
const exec=(input,user='postgres')=>execFileSync(bin+'psql',[...args,user],
  {input,encoding:'utf8',timeout:15000,stdio:['pipe','pipe','pipe']}).trim();
const service=(role,statement)=>'BEGIN; SET LOCAL ROLE sm_cert_'+role+'; '+statement+' COMMIT;';
const denied=(statement,why,user)=>assert.throws(()=>exec(statement,user),err=>err.stderr.includes(why));
const arg=q=>"'"+JSON.stringify(q).replaceAll("'","''")+"'::jsonb";
const admit=q=>service('approve','SELECT catalogo_privado.admit_station('+arg(q)+');');
const record=q=>service('flow','SELECT catalogo_privado.run_station('+arg(q)+');');
const rpc=s=>exec(s,'supabase_admin');
const reject=(s,msg)=>denied(s,msg,'supabase_admin');

// El segundo backend debe haber esperado al primero y fallar por el motivo previsto.
async function race(first,second,user,reason){
  const peers=[];
  try{
    for(let i=0;i<2;i++){
      const ps=spawn(bin+'psql',[...args,user],{timeout:15000,stdio:['pipe','pipe','pipe']});
      const lines=createInterface({input:ps.stdout})[Symbol.asyncIterator]();
      const peer={ps,done:once(ps,'close'),line:async()=>(await lines.next()).value,error:''};
      peers.push(peer);
      ps.stderr.on('data',buf=>{peer.error+=buf;});
      ps.stdin.write('SELECT pg_backend_pid();\n');
      peer.pid=Number(await peer.line());
    }
    const [a,b]=peers;
    assert.ok(first.endsWith(' COMMIT;'));
    a.ps.stdin.write(first.slice(0,-8)+" SELECT 'held';\n");
    if(user==='supabase_admin')assert.equal(await a.line(),'t');
    assert.equal(await a.line(),'held',a.error);
    b.ps.stdin.end(second+'\n');
    const until=Date.now()+1500;
    while(exec('SELECT '+a.pid+'=ANY(pg_blocking_pids('+b.pid+'))')!=='t'){
      assert.ok(Date.now()<until,'Falta contención');
      await new Promise(resolve=>setTimeout(resolve,15));
    }
    a.ps.stdin.end('COMMIT;\n');
    assert.equal((await a.done)[0],0);
    assert.equal((await b.done)[0],3);
    assert.ok(b.error.includes(reason),b.error);
  }finally{
    for(const {ps} of peers)if(ps.exitCode===null)ps.kill();
  }
}

export async function testTypes({sql,pair,order,command,sha,pin}){
  assert.equal(sql("SELECT current_database()='replay_lab' AND current_setting('listen_addresses')='' AND inet_server_addr() IS NULL"),'t');
  execFileSync(bin+'createdb',[...flags,'-O','postgres','-T','replay_lab',db]);
  try{
    const target=exec("SELECT encode(sha256(convert_to(concat_ws('|','sm-pair-v1',current_setting('cluster_name'),current_database(),'catalogo_privado.institution_profiles'::regclass::oid::text),'UTF8')),'hex')");
    const act=o=>command(o,undefined,undefined,target);
    const make=(n,site_type,origin)=>{
      const institution=exec("SELECT md5('laboratorio"+n+"')::uuid");
      return {...order,id:uuid(),target,site_type,institution,pair:pair(institution),origin};
    };
    const seed='https://posgrado.utec.edu.pe/cursos/programa-en-python';
    const ssr={...make(12,'traditional_ssr','https://posgrado.utec.edu.pe'),extra_seed:seed},other=make(2,ssr.site_type,'https://dos.invalid');
    const spa=make(5,'spa_js_heavy','https://www.datapath.ai'),shop=make(3,'ecommerce',dmc.origin);
    const events=[];
    const proof=active=>{
      const evidence=events.map(o=>({raw:JSON.stringify(o),approval:sha(JSON.stringify(o))}));
      const read=items=>JSON.parse(exec('BEGIN READ ONLY; SET LOCAL search_path=pg_catalog; '+pilotSQL(pin,items)+'; ROLLBACK;'));
      assert.deepEqual(read(evidence),{pairs:28,active,events:events.length,verified:true});
      assert.equal(read(evidence.slice(1)).verified,false);
      assert.equal(read([evidence[1],...evidence.slice(1)]).verified,false);
    };
    denied(act({...ssr,site_type:spa.site_type}),'Par, origen');
    denied(act({...ssr,site_type:undefined}),'Orden no acreditada');
    denied(act({...ssr,extra_seed:undefined}),'Par, origen');
    denied(act({...ssr,extra_seed:seed+'/'}),'Par, origen');
    denied(act({...spa,extra_seed:seed}),'Par, origen');
    denied(command(ssr,sha(JSON.stringify({...ssr,extra_seed:undefined})),undefined,target),'Orden no acreditada');
    await race(act(ssr),act(other),'postgres','Par, origen');
    exec(act(spa));exec(act(shop));
    events.push(ssr,spa,shop);
    proof(3);
    const stop=o=>({...o,id:uuid(),action:'disable',previous:o.id,extra_seed:undefined});
    denied(act({...stop(ssr),previous:shop.id}),'Par, origen');
    const context=o=>service('flow',"SELECT catalogo_privado.pair_context('"+o.institution+"');");
    const samples=JSON.parse(readFileSync(new URL('./dmc010.json',import.meta.url)));
    const {operator:actor,approver}=order;
    const jobs=[];
    for(const o of [ssr,spa,shop]){
      const ctx=JSON.parse(rpc(context(o)));
      assert.equal(ctx.profile.site_type,o.site_type);
      const who=o.institution;
      if(o===ssr){
        assert.deepEqual(ctx.seeds,[o.origin+'/cursos',seed]);
        assert.deepEqual(ctx.profile.seed_urls,ctx.seeds);
        assert.equal(exec("SELECT jsonb_array_length(seed_urls) FROM catalogo_privado.institution_profiles WHERE institution_id='"+who+"'"),'1');
        console.log('010 SSR enlace adicional en orden cotejada, proyección directa y perfil original intacto');
      }
      const fg1={institution:who,actor,pair:o.pair,job:uuid(),station:'FG1',url:o===shop?dmc.index:ctx.seeds.at(-1)};
      const url=o===shop?dmc.url:fg1.url;
      const raw=sha('Listado sintético '+o.site_type);
      if(o===ssr)reject(admit({...fg1,url:ctx.seeds[0]}),'Sin permiso');
      reject(admit({...fg1,pair:other.pair}),'Sin permiso');
      assert.equal(rpc(admit(fg1)),'t');
      reject(record({...fg1,status:200,raw}),'Falta evidencia');
      reject(record({...fg1,status:200,raw,candidate:other.origin+'/ficha'}),'Falta evidencia');
      const {proposal:src}=JSON.parse(rpc(record({...fg1,status:200,raw,candidate:url})));
      reject(admit({...fg1,job:uuid()}),'Sin permiso');
      const grant=(by,origin)=>service('approve',`SELECT catalogo_privado.approve_origin('${who}','${src}',
        '${uuid()}',decode('${by}','hex'),'${origin}',decode('${o.pair}','hex'),clock_timestamp()+interval '5 days');`);
      const fg2={...fg1,job:uuid(),station:'FG2',source:src,url};
      reject(admit(fg2),'Sin permiso');
      reject(grant(actor,o.origin),'Propuesta no disponible');
      reject(grant(approver,other.origin),'Origen no acreditado');
      rpc(grant(approver,o.origin));
      reject(grant(approver,o.origin),'Propuesta no disponible');
      reject(admit({...fg2,url:url+'/otra'}),'Sin permiso');
      jobs.push(fg2);
    }
    reject(admit({...jobs[1],source:jobs[0].source}),'Sin permiso');
    // Parada con lote ya admitido y todavía sin recibo. El cambio de rol solo
    // selecciona el custodio ordinario en el clúster local. No se abre otra lectura.
    const pending=admit(jobs[1]).slice(0,-8);
    const cancel=act(stop(spa)).slice(6,-8);
    assert.equal(rpc(pending+' SET LOCAL ROLE NONE; SET LOCAL SESSION AUTHORIZATION postgres; '+cancel+
      ` SELECT phase,(SELECT count(*) FROM catalogo_privado.institutions WHERE is_active),
               (SELECT count(*) FROM catalogo_privado.flow_receipt WHERE batch='${jobs[1].job}')
        FROM catalogo_privado.flow_batch WHERE batch='${jobs[1].job}'; ROLLBACK;`),'t\nfailed|2|0');
    proof(3);
    console.log('010 parada con FG2 admitido. Lote cerrado sin recibo inventado y otros dos tipos activos. ROLLBACK.');
    // En un subensayo se pierde la respuesta. Ni con otro id se repite la captura.
    reject(admit(jobs[0]).slice(0,-8)+" SET LOCAL ROLE sm_cert_flow; SELECT catalogo_privado.run_station("+
      arg({...jobs[0],status:503})+"); SET LOCAL ROLE sm_cert_approve; SELECT catalogo_privado.admit_station("+
      arg({...jobs[0],job:uuid()})+"); ROLLBACK;",'pilot_fg2_once');
    const ingest=job=>{
      const initial=samples.initial;
      const n=jobs.indexOf(job);
      const data=n===2?initial:{raw:sha(job.url),fields:{course:uuid(),category:uuid(),category_name:'Tema '+n,
        slug:'ensayo-'+n,edition:String(n+2),zone:'America/Lima',name:'Ficha sintética '+n,start:'2099-03-04',
        authority:'Ensayo',course_type:'course',price_status:'consultar'}};
      const payload={...job,...data,status:200,rawRef:uuid(),stages:initial.stages.map(row=>({
        ...row,ref:uuid(),digest:n===2?row.digest:sha(job.url+row.stage)}))};
      reject(record({...payload,inference:{used:true,provider:'openai',model:'gpt-4.1-mini',duration:false,mode:false}}),'Procedencia');
      reject(record({...payload,stages:[]}), 'Clasificación incompleta');
      if(n===2)reject(record({...payload,dmc:undefined}),'Captura DMC');
      assert.equal(JSON.parse(rpc(record(payload))).course,data.fields.course);
      reject(admit({...job,job:uuid()}),'Sin permiso');
      reject(record(payload),'Lote cerrado');
    };
    await race(admit(jobs[0]),admit({...jobs[0],job:uuid()}),'supabase_admin','Lote en curso');
    ingest(jobs[0]);
    for(const job of jobs.slice(1)){
      assert.equal(rpc(admit(job)),'t');
      ingest(job);
    }
    assert.equal(exec(`SELECT count(*),count(DISTINCT site_type),count(DISTINCT c.id),count(DISTINCT listing_hash)
      FROM catalogo_privado.courses c JOIN catalogo_privado.institution_profiles p USING(institution_id)
      JOIN catalogo_privado.source_proposal s USING(institution_id) WHERE s.detail_url=c.url`),'3|3|3|3');
    console.log('010 contención real en activación y FG2. Tres tipos, tres propuestas aprobadas, tres fichas sin publicación.');
    const remaining=[ssr,spa,shop];
    for(const o of [spa,shop,ssr]){
      const off=stop(o);
      exec(act(off));events.push(off);
      remaining.splice(remaining.indexOf(o),1);
      proof(remaining.length);
      reject(context(o),'no rows');
      for(const live of remaining)assert.equal(JSON.parse(rpc(context(live))).pair,live.pair);
      denied(act(off),'Par, origen');
      denied(act({...o,id:uuid()}),'Par, origen');
    }
    denied(act(other),'Par, origen');
    assert.equal(exec('SELECT count(*) FROM catalogo_privado.decision'),'0');
    console.log('010 cierres independientes 3→2→1→0, seis órdenes conciliadas. Sin reapertura ni reutilización.');
  }finally{
    execFileSync(bin+'dropdb',[...flags,'--force',db]);
  }
}
