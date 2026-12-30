// Vinculación de servicio exclusiva. Sin rutas de ingreso ni credenciales de negocio.
import {check} from './contrato.mjs';
export async function capture(request,env,read=fetch){
  const url=new URL(request.url);
  check(request.method==='GET'&&!request.body&&url.protocol==='https:'&&!url.username&&!url.password&&
    !url.search&&!url.port&&!url.hash&&/^[a-z0-9-]+(?:[.][a-z0-9-]+)*[.][a-z]{2,}$/.test(url.hostname));
  const allowed=JSON.parse(env.PERMITTED_URLS);
  check(Array.isArray(allowed)&&allowed.includes(url.href));
  // No se propagan cabeceras, redirecciones, cookies ni identidad del llamante.
  const result=await read(url.href,{method:'GET',credentials:'omit',cache:'no-store',redirect:'error',
    signal:AbortSignal.timeout(9500)});
  check(result.url===url.href&&!result.redirected&&!result.headers.has('location'));
  return result;
}
export default {fetch:(req,env)=>capture(req,env)};
