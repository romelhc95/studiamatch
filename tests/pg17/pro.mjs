// Exclusivamente el socket privado recién creado por free-nueva.sh --pro.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {lstatSync,readdirSync,readFileSync} from 'node:fs';
import {baseline,witnessSQL} from '../../db/pro.mjs';
const host=process.env.PGHOST;
assert.match(host,/^\/tmp\/sm-nueva\.[A-Za-z0-9]{8}$/);
const directory=lstatSync(host);
assert.ok(directory.isDirectory()&&directory.uid===process.getuid()&&(directory.mode&0o777)===0o700);
assert.ok(lstatSync(host+'/.s.PGSQL.55391').isSocket()&&process.getuid()!==0);
const sql=input=>execFileSync('/usr/lib/postgresql/17/bin/psql',
  ['-X','-w','-qAt','-h',host,'-p','55391','-d','catalog_lab','-U','postgres','-v','ON_ERROR_STOP=1','-v','VERBOSITY=verbose'],
  {input,timeout:30000,encoding:'utf8',stdio:['pipe','pipe','pipe']}).trim();
assert.match(process.argv[2],/^sm_lab_[a-f0-9-]{36}$/);
assert.equal(sql("SELECT current_setting('cluster_name')"),process.argv[2]);
const denied=(query,code)=>assert.throws(()=>sql(query),e=>e.stderr.includes(code));
const options={project:'prolaboratorioabcdef',environment:'PG17-LAB',witness:sql(witnessSQL)};
const {install,verify,inventory,issuer}=baseline(options);
assert.equal(install,baseline(options).install);
assert.ok(!install.includes('qulwlgpjoqkkwzinqsjh')&&!install.includes('studiamatch-cert-v2'));
for(const p of [{environment:'PRO'},{environment:'develop'},{project:'qulwlgpjoqkkwzinqsjh'},{witness:''}])
  assert.throws(()=>baseline({...options,...p}));
denied(baseline({...options,witness:'0'.repeat(64)}).install,'Destino Pro incorrecto');
denied('CREATE TABLE public.extra(id int);'+install,'catálogo vacío');
sql('DROP TABLE public.extra');
denied("INSERT INTO supabase_migrations.schema_migrations(version) VALUES('otra');"+install,'Destino no vacío');
sql("DELETE FROM supabase_migrations.schema_migrations WHERE version='otra'");
denied(install.replace('COMMIT;','SELECT 1/0; COMMIT;'),'22012');
assert.equal(sql("SELECT to_regnamespace('sm_pro') IS NULL AND to_regnamespace('catalogo_privado') IS NULL AND to_regrole('sm_admin_reader') IS NULL"),'t');
console.log('Destino, base ocupada e historial ajeno rechazados. Fallo final revierte DDL, roles y diario');
sql(install);
const receipt=()=>sql("SELECT row_to_json(j) FROM sm_pro.journal j");
const prior=receipt();
execFileSync('/usr/lib/postgresql/17/bin/pg_ctl',['-D',host+'/data','-l',host+'/banco.log','-s','-w','restart'],{timeout:30000});
assert.equal(sql("SELECT current_setting('cluster_name')"),process.argv[2]);
sql(verify);
denied(install,'Destino no vacío');
assert.equal(receipt(),prior);
assert.equal(sql("SELECT count(*) FROM supabase_migrations.schema_migrations"),'0');
const tables=sql("SELECT format('%I.%I',nspname,relname) FROM pg_class JOIN pg_namespace ON relnamespace=pg_namespace.oid WHERE nspname IN ('catalogo_privado','admin_privado') AND relkind='r' AND relrowsecurity AND relforcerowsecurity").split('\n');
assert.equal(tables.length,36);
assert.equal(sql(['auth.users',...tables].map(t=>'SELECT count(*) FROM '+t).join(' UNION ALL ')).split('\n').every(n=>n==='0'),true);
const canonical=inventory.replace('pg_get_functiondef(p.oid)',()=>"replace(replace(replace(pg_get_functiondef(p.oid),$$ OR ref<>'"+options.project+"'$$,''),'"+options.project+"','qulwlgpjoqkkwzinqsjh'),'studiamatch-pro-v1','studiamatch-cert-v2')");
const observed=q=>sql("SET search_path=pg_catalog;"+q+";");
assert.equal(observed(inventory),JSON.parse(prior).layout);
assert.equal(observed(canonical),'b67aa51fd2b3307501139afbb7261be5334b93807d7f76f05f0606e90c745eea');
console.log('36 tablas vacías RLS forzada, 021 canónica',observed(canonical),'Pro sintética',observed(inventory));
assert.equal(sql("SET ROLE anon; SELECT version FROM public.studiamatch_esquema_certificacion UNION ALL SELECT version FROM public.studiamatch_version_certificacion;"),'20270101190021\n20261229032727');
for(const role of ['anon','authenticated','service_role']){
  denied('SET ROLE '+role+'; SELECT * FROM sm_pro.journal','42501');
  denied('SET ROLE '+role+'; SELECT * FROM admin_privado.signing_keys','42501');
  denied('SET ROLE '+role+'; SELECT * FROM catalogo_privado.routine_run','42501');
}
for(const rpc of ['site','panel','routine','flow','enrol','approve','night','release']){
  denied("SET ROLE anon; SELECT public.sm_"+rpc+"('{}','');",'42501');
}
const claims=iss=>"BEGIN; GRANT sm_admin_reader TO postgres WITH ADMIN FALSE, INHERIT FALSE, SET TRUE GRANTED BY postgres; SET LOCAL ROLE sm_admin_reader; SELECT catalogo_privado.https_claims('anon',jsonb_build_object('role','anon','iss','"+iss+"'),'site',NULL); ROLLBACK;";
assert.equal(sql(claims(issuer)),'t');
assert.equal(sql(claims('https://otro.invalid/auth/v1')),'f');
denied('REVOKE SELECT ON public.studiamatch_esquema_certificacion FROM anon;'+verify,'Contrato Pro incorrecto');
console.log('C5 · reinicio sin duplicar, 008 y 021, RPC y diario cerrados, emisor ajeno y deriva rechazados');
import {plan} from '../../web/scripts/migraciones.mjs';
const files=readdirSync('../../db',{recursive:true}).map(p=>'db/'+p).filter(p=>lstatSync('../../'+p).isFile());
const read=p=>readFileSync('../../'+p,'utf8');
assert.equal(plan(files,read).length,JSON.parse(read('db/migraciones.json')).migrations.length);
assert.throws(()=>plan(files,p=>read(p)+(p==='db/pro.mjs'?' ':'')),/base Pro distinta/);
