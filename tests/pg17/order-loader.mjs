// Solo en el proceso de pruebas. El lector se contrasta por separado con profiles011.json.
function moduleFrom(text){return {shortCircuit:true,url:'data:text/javascript,'+encodeURIComponent(text)};}
export async function resolve(spec,context,next){
  if(spec==='cloudflare:workers')return moduleFrom(
    'export class WorkerEntrypoint{constructor(env){this.env=env}};export class WorkflowEntrypoint extends WorkerEntrypoint{}');
  if(context.parentURL?.includes('/scripts/certificacion/services/')){
    if(spec==='./https.mjs')return moduleFrom('export const database=(e,scope)=>e.CF_VERSION_METADATA||scope.startsWith("observe_")?globalThis.inspectDatabase(e,scope):globalThis.orderDatabase(scope)');
    if(spec==='../course.mjs' && context.parentURL.endsWith('/flow.mjs')){
      return moduleFrom(`import * as src from '${new URL(spec,context.parentURL)}';
        export const monitorFor=src.monitorFor;
        export const discover=(_body,_ctx,_url,rule)=>[rule.url];
        export const courseReader=rule=>({...src.courseReader(rule),normalized:bytes=>JSON.parse(bytes.toString())});`);
    }
  }
  return next(spec,context);
}
