// Después de ensayo.cjs. Reutiliza los estilos ya compilados en el job aislado.
import {execFileSync} from 'node:child_process';
import {cpSync,symlinkSync,mkdtempSync,readdirSync,rmSync} from 'node:fs';
import {join,resolve,basename} from 'node:path';
import {register} from 'node:module';
import {pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';

const services='scripts/certificacion/services';
const root=mkdtempSync(join(tmpdir(),'paquetes-'));
const pack=join(root,'pack');
function run(...args){
  execFileSync(process.execPath,args,{cwd:root,stdio:'inherit',env:{
    ...process.env,STUDIAMATCH_BUILD_TARGET:'certificacion',
    NODE_PATH:[resolve(services,'node_modules'),resolve('web/node_modules')].join(':'),
  }});
}
try{
  for(const dir of ['scripts/certificacion','admin']){
    cpSync(dir,join(root,dir),{recursive:true,filter:path=>basename(path)!=='node_modules'});
  }
  symlinkSync(resolve('web'),join(root,'web'),'dir');
  run('admin/cloudflare/compilar-previa.cjs',resolve('web'),'admin/cloudflare');
  run(resolve('web/node_modules/typescript/bin/tsc'),'--allowJs','--skipLibCheck','--strict',
    '--target','es2022','--module','commonjs','--moduleResolution','node','--outDir','queue','admin/cloudflare/queue.ts');
  run(resolve('tests/catalogo/ficha-018.cjs'));
  run(services+'/build.mjs',pack);
  const entries=['admin','approve','custody','enrol','flow','manual','night','panel','site'].map(name=>name+'.mjs');
  assert.deepEqual(readdirSync(pack).sort(),entries);
  for(const name of entries)run('--check',join(pack,name));
  // Node carga los ESM finales. Solo el módulo propio del runtime se sustituye.
  register('data:text/javascript,'+encodeURIComponent(`
    export function resolve(id,context,next) {
      if(id==='cloudflare:workers') return {shortCircuit:true,url:'data:text/javascript,export class DurableObject {} export class WorkerEntrypoint {} export class WorkflowEntrypoint {constructor(ctx,env){this.env=env}}'};
      return next(id,context);
    }
  `));
  for(const entry of ['Flow','Enrol','Panel']){
    const mod=await import(pathToFileURL(join(pack,entry.toLowerCase()+'.mjs')));
    assert.equal(typeof mod.default,'function',entry);
    assert.equal(mod[entry],mod.default,entry+' requiere un alias de la clase predeterminada');
    assert.equal(typeof mod.default.prototype.databaseReady,'function',entry);
    assert.ok(!('fetch' in mod.default.prototype),entry+' solo admite RPC');
  }
  const vault=await import(pathToFileURL(join(pack,'custody.mjs')));
  assert.equal(vault.default,vault.Seal);
  assert(!('fetch' in vault.Engine.prototype) && !('fetch' in vault.Seal.prototype));
  assert(!('seal' in vault.Engine.prototype) && !('enrich' in vault.Seal.prototype));
  const seal=new vault.Seal(),engine=new vault.Engine();
  let calls=0;
  seal.env=engine.env={CERT_WORKERS_AI_ENABLED:'1',AI:{async run(model){
    calls++;
    assert.equal(model,'@cf/meta/llama-3.3-70b-instruct-fp8-fast');
    return {response:{duration:'4 horas',mode:null}};
  }}};
  seal.env.AI.models=async()=>[{name:'@cf/meta/llama-3.3-70b-instruct-fp8-fast'},{name:'ajeno'}];
  assert.deepEqual(await seal.directory(false),{source:'local',enabled:['cloudflare']});
  assert(!('directory' in vault.Engine.prototype));
  const options=await seal.catalog('cloudflare');
  assert.equal(options.length,1);
  const [sealed]=options;
  assert.equal(calls,0);
  assert(!('catalog' in vault.Engine.prototype) && !('seal' in vault.Seal.prototype));
  const output=await engine.enrich(sealed,{description:'4 horas',missing:['duration']});
  assert.equal(output.answer.duration,'4 horas');
  assert.deepEqual(output.attempts,[{...sealed,result:'confirmed'}]);
  assert.equal(calls,1);
  console.log('Custodia aislada. Seal y Engine compilados con enlace AI simulado.');
  for(const service of ['site','approve','flow']){
    const {Probe}=await import(pathToFileURL(join(pack,service+'.mjs')));
    assert.equal(typeof Probe.prototype.check,'function');assert.ok(!('fetch' in Probe.prototype));
  }
  const nightModule=await import(pathToFileURL(join(pack,'night.mjs')));
  const {Night}=nightModule;
  for(const name of ['Night','StationStep','OriginStep','Custodian','Reader','Witness','Prover','Inspector']){
    assert.equal(typeof nightModule[name],'function',name);
    assert.ok(!('fetch' in nightModule[name].prototype));
  }
  assert.equal(typeof Night.prototype.scheduled,'function');
  assert.equal(typeof Night.prototype.advance,'function');
  assert.ok(!('fetch' in Night.prototype));
  const {Manual}=await import(pathToFileURL(join(pack,'manual.mjs')));
  const {testManual}=await import('./manual.mjs');
  await testManual(Manual);
  console.log('Nueve módulos de certificación compilados y verificados, incluido el conductor privado');
  if(process.argv[2])execFileSync(process.execPath,['tests/catalogo/delivery.mjs',process.argv[2],pack],{stdio:'inherit'});
}finally{
  rmSync(root,{recursive:true,force:true});
}
