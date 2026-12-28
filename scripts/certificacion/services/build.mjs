// Ejecutar en la raíz tras compilar el detalle de certificación y sus estilos.
import {createRequire} from 'node:module';
import {resolve,dirname} from 'node:path';
import {readFileSync,mkdirSync,existsSync} from 'node:fs';
const {build}=createRequire(import.meta.url)('esbuild');
const out=resolve(process.argv[2]);
mkdirSync(out);
const base='scripts/certificacion/services/';
const opts={bundle:true,minify:true,platform:'node',format:'esm',target:'es2022',
  nodePaths:(process.env.NODE_PATH||'').split(':').filter(Boolean),conditions:['workerd'],
  external:['cloudflare:*','pg-native'],define:{'process.env.NODE_ENV':'"production"'},
  banner:{js:"import {createRequire as makeRequire} from 'node:module';const require=makeRequire('/worker.mjs');"}};
await build({...opts,stdin:{contents:"import pg from 'pg';export default pg;",resolveDir:resolve(base)},
  outfile:out+'/pg.mjs'});
for(const name of ['approve','flow','enrol','panel','site','custody','admin']){
  const entry=name==='admin'?'admin/cloudflare/certification-free.mjs':base+name+'.mjs';
  await build({...opts,entryPoints:[entry],outfile:out+'/'+name+'.mjs',plugins:[{
    name:'detalle',
    setup(builder){
      builder.onResolve({filter:/^pg$/},()=>({path:'./pg.mjs',external:true}));
      builder.onLoad({filter:/private-detail\.mjs$/},({path})=>{
        const css=readFileSync(dirname(path)+'/detail/public.css','utf8');
        const contents=readFileSync(path,'utf8')
          .replace(/^import .* from 'node:(fs|module)';$|^const require = .*;$/gm,'')
          .replace(/existsSync\(new URL\(.*\)\)/,String(existsSync(dirname(path)+'/detail/components/courses/EditionBar.js')))
          .replace(/readFileSync\(new URL\(.*'utf8'\)/,()=>JSON.stringify(css));
        if(!contents.includes(JSON.stringify(css))||/existsSync|createRequire/.test(contents))throw Error('Detalle incompatible');
        return {contents,loader:'js'};
      });
    }
  }]});
}
