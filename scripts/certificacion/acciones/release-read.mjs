import {importPKCS8,SignJWT} from 'jose';
import {check,json,repo,repoId,whole} from './contrato.mjs';

const base='https://api.github.com/repos/'+repo+'/';
const allowed=/^(?:branches\/develop|git\/commits\/[a-f0-9]{40}|commits\/[a-f0-9]{40}\/pulls\?per_page=100|pulls\/[1-9]\d*(?:\/(?:files|reviews)\?per_page=100)?|actions\/runs\/[1-9]\d*(?:\/attempts\/[1-9]\d*\/jobs\?per_page=100)?|actions\/workflows\/catalogo\.yml\/runs\?event=push&status=success&per_page=1&branch=develop|actions\/workflows\/entrega-cert\.yml\/runs\?head_sha=[a-f0-9]{40}&per_page=100|contents\/\.github\/workflows\/entrega-cert\.yml\?ref=[a-f0-9]{40})$/;
const permissions={actions:'read',contents:'read',pull_requests:'read'};
const common={redirect:'error',cache:'no-store',credentials:'omit'};
const headers=value=>({'User-Agent':'StudiaMatch-Release',Accept:'application/vnd.github+json',Authorization:'Bearer '+value});

export function diagnostic(r,now=Date.now()){
  const number=k=>/^\d{1,12}$/.test(r.headers.get(k)??'')?Number(r.headers.get(k)):null;
  const remaining=number('x-ratelimit-remaining'),reset=number('x-ratelimit-reset'),delay=number('retry-after');
  const resource=r.headers.get('x-ratelimit-resource');
  const kind=r.status===401?'identity':remaining===0?'quota':delay!==null||r.status===429?'throttled':'undetermined';
  return {status:r.status,kind,remaining,resource:['core','search','actions_runner_registration'].includes(resource)?resource:null,
    notBefore:kind==='identity'?null:Math.max(now+180000,(reset??0)*1000+1000,now+(delay??0)*1000)};
}

export class IssuanceWait extends Error {
  constructor(until,status){super('Espera de emisión');this.until=until;this.status=status;}
}

// Una instancia del Durable Object. La credencial nunca se guarda en storage.
export function reader(env,transport=fetch){
  if(env.BRANCH==='main'&&env.TARGET==='production')return transport;
  const {READ_APP_ID:id,READ_INSTALLATION_ID:installation,READ_PKCS8:pem}=env;
  check(env.BRANCH==='develop'&&env.TARGET==='certification');
  check(!Object.hasOwn(env,'READ_PAT')&&whole(id)&&whole(installation)&&typeof pem==='string'&&pem.startsWith('-----BEGIN PRIVATE KEY-----'));
  let cached;
  async function token(signal){
    if(cached&&Date.now()+120000<cached.until)return cached.token;
    const now=Math.floor(Date.now()/1000);
    const jwt=await new SignJWT({}).setProtectedHeader({alg:'RS256'}).setIssuer(id)
      .setIssuedAt(now-60).setExpirationTime(now+480).sign(await importPKCS8(pem,'RS256'));
    const r=await transport('https://api.github.com/app/installations/'+installation+'/access_tokens',{
      ...common,method:'POST',signal,headers:{...headers(jwt),'Content-Type':'application/json'},
      body:JSON.stringify({repository_ids:[Number(repoId)],permissions})});
    if([401,403,429].includes(r.status))console.warn('Release App',diagnostic(r));
    check(!r.redirected&&(!r.url||r.url==='https://api.github.com/app/installations/'+installation+'/access_tokens'));
    if(r.status===403||r.status===429){
      const now=Date.now(),{remaining,notBefore}=diagnostic(r,now);
      const reset=r.headers.get('x-ratelimit-reset'),retry=r.headers.get('retry-after');
      if((remaining===0&&/^\d{1,12}$/.test(reset)&&Number(reset)*1000>now)||/^[1-9]\d{0,11}$/.test(retry))
        throw new IssuanceWait(notBefore,r.status);
    }
    check(r.status===201);
    const data=await json(new Response(r.body,{headers:r.headers}),32768);
    const until=Date.parse(data.expires_at);
    check(until>Date.now()+120000&&until<=Date.now()+3660000&&typeof data.token==='string'&&
      /^ghs_[A-Za-z0-9_.-]{20,4096}$/.test(data.token)&&
      Object.keys(permissions).every(k=>data.permissions?.[k]==='read')&&
      Object.entries(data.permissions).every(([k,v])=>v==='read'&&(k==='metadata'||Object.hasOwn(permissions,k)))&&
      data.repository_selection==='selected'&&Array.isArray(data.repositories)&&data.repositories.length===1&&
      data.repositories[0]?.id===Number(repoId)&&data.repositories[0].full_name===repo);
    cached={token:data.token,until};
    return cached.token;
  }
  return async(url,options)=>{
    check(typeof url==='string'&&url.startsWith(base)&&allowed.test(url.slice(base.length))&&new URL(url).href===url&&
      (options.method??'GET')==='GET'&&options.body==null&&options.redirect==='error'&&options.signal);
    const {signal}=options;
    let r;
    try{
      const credential=await token(signal);
      r=await transport(url,{...common,method:'GET',signal,headers:headers(credential)});
      check(!r.redirected&&(r.url===''||r.url===url)&&!(r.status>=300&&r.status<400));
    }catch(error){
      if(error instanceof IssuanceWait)throw error;
      if(signal.aborted)throw signal.reason;
      throw Error('Lectura privada de Release no confirmada');
    }
    if(r.status===401)cached=undefined;
    if([401,403,429].includes(r.status))console.warn('Release GET',diagnostic(r));
    return r;
  };
}
