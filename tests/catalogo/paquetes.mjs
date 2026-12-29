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
  run(services+'/build.mjs',pack);
  const entries=['admin','approve','custody','enrol','flow','manual','panel','site'].map(name=>name+'.mjs');
  assert.deepEqual(readdirSync(pack).sort(),entries);
  for(const name of entries)run('--check',join(pack,name));
  // Node carga los ESM finales. Solo el módulo propio del runtime se sustituye.
  register('data:text/javascript,'+encodeURIComponent(`
    export function resolve(id,context,next) {
      if(id==='cloudflare:workers') return {shortCircuit:true,url:'data:text/javascript,export class WorkerEntrypoint {} export class WorkflowEntrypoint {constructor(ctx,env){this.env=env}}'};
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
  const {Manual}=await import(pathToFileURL(join(pack,'manual.mjs')));
  const {testManual}=await import('./manual.mjs');
  await testManual(Manual);
  console.log('Ocho módulos de certificación compilados y verificados, incluido el conductor privado');
}finally{
  rmSync(root,{recursive:true,force:true});
}
