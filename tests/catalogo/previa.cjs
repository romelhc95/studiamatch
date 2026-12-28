// Herramienta aislada del ensayo. Solo compila código y estilos, sin acceso a borradores.
const fs=require('node:fs'), path=require('node:path'), ts=require('typescript');
const assert=require('node:assert/strict');
// Arguments: compiled local Next project, then the compiled admin/cloudflare directory.
assert.equal(process.argv.length, 4);
const site=path.resolve(process.argv[2]);
const root=path.join(site,'src'), out=path.resolve(process.argv[3],'detail');
assert.ok(fs.existsSync(path.join(process.argv[3],'private-detail.mjs')) && !fs.existsSync(out));
assert.equal(process.env.STUDIAMATCH_BUILD_TARGET,'local-ediciones');
const entries=['components/Header','components/Footer','components/courses/EditionBar','components/courses/CoursePublicRenderer'];
const done=new Set();
function compile(id) {
  assert.match(id,/^[\w/-]+$/);
  if (done.has(id)) return;
  done.add(id);
  const file=path.join(root,id)+(fs.existsSync(path.join(root,id+'.tsx'))?'.tsx':'.ts');
  const content=fs.readFileSync(file,'utf8');
  const code=ts.transpileModule(content,{fileName:file,compilerOptions:{
    module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX,esModuleInterop:true
  }}).outputText.replace(/require\("(@\/|\.\.?\/)([\w/-]+)"\)/g,(_,prefix,tail)=>{
    const dep=prefix==='@/'?tail:path.join(path.dirname(id),prefix,tail);
    compile(dep);
    return 'require("./'+path.relative(path.dirname(id),dep)+'.js")';
  });
  const dst=path.join(out,id+'.js');
  fs.mkdirSync(path.dirname(dst),{recursive:true});
  fs.writeFileSync(dst,code);
}
entries.forEach(compile);
require(path.join(site,'.next/server/app/page_client-reference-manifest.js'));
const manifest=globalThis.__RSC_MANIFEST['/page'];
const list=Object.entries(manifest.entryCSSFiles).filter(([k])=>/\/app\/(layout|page)$/.test(k)).flatMap(([,files])=>files);
let css=Array.from(new Map(list.map(c=>[c.path,c])).values()).map(c=>{
  assert.match(c.path,/^static\/css\/[\w.-]+\.css$/);
  return fs.readFileSync(path.join(site,'.next',c.path),'utf8');
}).join('\n');
assert(css.includes('.sm-nav') && css.includes('.edition-choices') && css.includes('.min-h-screen'));
let embedded=0;
css=css.replace(/url\(["']?\/fonts\/(Inter-(?:Regular|Medium|SemiBold)\.otf)["']?\)/g,(_,name)=>{
  embedded++;
  return 'url(data:font/otf;base64,'+fs.readFileSync(path.join(site,'public/fonts',name)).toString('base64')+')';
});
assert.equal(embedded,3);
assert(!/<\/style|@import/i.test(css));
fs.writeFileSync(out+'/public.css',css);
console.log('SSR local',done.size,'módulos, CSS del layout',list.map(c=>c.path),embedded,'fuentes Inter');
