import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {groups,digest} from './delivery.mjs';
import {unpack} from './packet.mjs';

const [flows,services,run,sha,tree,before,out]=process.argv.slice(2);
const modules={};
for(const [scope,list] of Object.entries(groups))for(const name of list){
  const bytes=readFileSync(join(scope==='flows'?flows:services,name+'.mjs'));
  modules[name]={sha256:await digest(bytes),data:bytes.toString('base64')};
}
const raw=JSON.stringify({run,sha,tree,before,modules});
await unpack(raw);
writeFileSync(out,raw,{flag:'wx'});
