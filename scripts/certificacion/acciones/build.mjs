import {createRequire} from 'node:module';
import {mkdirSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const {build}=createRequire(new URL('../services/package.json',import.meta.url))('esbuild');
const out=resolve(process.argv[2]);
mkdirSync(out);
for(const name of ['pulso','pasarela','routine-gateway','dispatch','release','stage','activate','delivery-database','delivery-services','delivery-flows','delivery-admin','production','public-source']){
  await build({entryPoints:[fileURLToPath(new URL(name+'.mjs',import.meta.url))],
    outfile:resolve(out,name+'.mjs'),bundle:true,format:'esm',platform:'node',target:'es2022',
    external:['cloudflare:*'],conditions:['workerd'],minify:true});
}
