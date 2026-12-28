// Después de ensayo.cjs. Reutiliza los estilos ya compilados en el job aislado.
import {execFileSync} from 'node:child_process';
import {cpSync,symlinkSync,mkdtempSync,readdirSync,rmSync} from 'node:fs';
import {join,resolve,basename} from 'node:path';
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
  const entries=['admin','approve','custody','enrol','flow','panel','pg','site'].map(name=>name+'.mjs');
  assert.deepEqual(readdirSync(pack).sort(),entries);
  for(const name of entries)run('--check',join(pack,name));
  console.log('Ocho módulos de certificación compilados y verificados');
}finally{
  rmSync(root,{recursive:true,force:true});
}
