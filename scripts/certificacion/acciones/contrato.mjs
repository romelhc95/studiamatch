export const repo='romelhc95/studiamatch', repoId='1510608913', ownerId='18040405';
export const file='.github/workflows/piloto-014.yml';
export const tagPattern=/^cert-fg-014-[0-9a-f]{32}$/;
export const whole=x=>typeof x==='string'&&/^[1-9][0-9]{0,18}$/.test(x);
export const revision=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
export const check=value=>{if(!value)throw Error('Control de certificación no acreditado');};
export function exact(obj,keys){
  check(obj&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&
    keys.every(k=>Object.hasOwn(obj,k)));
}
export function endpoint(tag){
  check(tagPattern.test(tag));
  // Una única etiqueta protegida y un host de certificación bajo control del proyecto.
  return 'https://fg014-'+tag.slice(-32)+'.studiamatch.com/pulso';
}
export const audience=(tag,n,method)=>'urn:studiamatch:cert:014:'+tag+':'+n+':'+method;
export const actions=['enable','FG1','origin','FG2','FG3','disable'];
export const schools=['DMC','DataPath','UTEC'];
export function report(x,n){
  exact(x,['n','school','operation','end']);
  check(x.n===n && schools.includes(x.school)&&actions.includes(x.operation)&&
    ['continue','complete','stopped'].includes(x.end)&&
    (x.end==='continue'||x.operation==='disable'));
  return x;
}
export async function json(response,max=16384){
  check(response.status===200 && !response.redirected && Number(response.headers.get('content-length')||0)<=max);
  const stream=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
  let raw='',total=0;
  try{
    for(;;){
      const {done,value}=await stream.read();
      if(done)break;
      total+=value.length;check(total<=max);
      raw+=decoder.decode(value,{stream:true});
    }
    return JSON.parse(raw+decoder.decode());
  }finally{await stream.cancel();}
}
export async function head(tag,sha,read=fetch,ruleset){
  check(tagPattern.test(tag)&&revision(sha));
  const get=async suffix=>json(await read('https://api.github.com/repos/'+repo+suffix,{
    headers:{Accept:'application/vnd.github+json','User-Agent':'StudiaMatch-cert-014'},
    credentials:'omit',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(5000)
  }),131072);
  // ref_protected existe en el contexto del job. La pasarela verifica también
  // la regla efectiva por separado, sin depender de que el JWT contenga ese campo.
  if(ruleset!==undefined){
    check(whole(ruleset));
    const r=await get('/rulesets/'+ruleset), pattern=r.conditions?.ref_name;
    check(String(r.id)===ruleset&&r.source===repo&&r.source_type==='Repository'&&r.target==='tag'&&
      r.enforcement==='active'&&Array.isArray(pattern?.include)&&pattern.include.length===1&&
      ['refs/tags/cert-fg-014-*','refs/tags/'+tag].includes(pattern.include[0])&&
      Array.isArray(pattern.exclude)&&pattern.exclude.length===0&&Array.isArray(r.rules)&&
      ['creation','update','deletion'].every(type=>r.rules.some(row=>row.type===type)));
  }
  const ref=await get('/git/ref/tags/'+tag);
  check(ref.ref==='refs/tags/'+tag&&ref.object?.type==='commit'&&ref.object.sha===sha);
  const branch=await get('/branches/develop');
  check(branch.name==='develop'&&branch.protected===true&&branch.commit?.sha===sha);
}
