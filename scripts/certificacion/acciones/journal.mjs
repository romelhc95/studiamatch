import {check,revision} from './contrato.mjs';

// Un registro por destino. La reserva se confirma antes de llamar al vínculo
// de publicación. Solo una lectura independiente permite mover la cabecera.
export function publisher(storage,env){
  const target=env.TARGET;
  check(['production','certification'].includes(target)&&revision(env.INITIAL_HEAD));
  const prior=async s=>(await s.get('head'))??env.INITIAL_HEAD;
  const port=component=>{
    check(component!=='pages'||target==='production');
    check(['database','admin','services','flows','pages'].includes(component));
    return env[component.toUpperCase()];
  };
  return {
    target:()=>target,
    async previous(scope){check(scope===target);return prior(storage);},
    async reserve(request){
      const {component,sha,tree}=request;
      check(request.target===target&&revision(sha)&&revision(tree)&&port(component));
      return storage.transaction(async tx=>{
        const pending=await tx.get('pending');
        if(pending&&(pending.sha!==sha||pending.tree!==tree||pending.sent||pending.done.includes(component)))return false;
        const current=await prior(tx);
        if(current===sha||current!==request.before)return false;
        await tx.put('pending',{sha,tree,component,sent:'reserved',done:pending?.done??[]});
        return true;
      });
    },
    async publish(request){
      check(request.target===target);
      await storage.transaction(async tx=>{
        const p=await tx.get('pending');
        check(p?.sent==='reserved'&&p.component===request.component&&p.sha===request.sha&&p.tree===request.tree);
        await tx.put('pending',{...p,sent:'uncertain'});
      });
      // En Free Git ya aplica la migración. Solo conciliar su lectura.
      if(target==='certification'&&request.component==='database')return;
      await port(request.component).publish(request);
    },
    async effective(scope,component){
      check(scope===target);
      const cut=await port(component).effective();
      await storage.transaction(async tx=>{
        const p=await tx.get('pending');
        check(p?.sent==='uncertain'&&component===p.component&&component===cut.component&&cut.target===target&&
          cut.sha===p.sha&&cut.tree===p.tree);
        await tx.put('pending',{...p,sent:null,done:[...p.done,component]});
      });
      return cut;
    },
    async complete(before,sha,tree,parts){
      check(revision(before)&&revision(sha)&&revision(tree)&&Array.isArray(parts));
      await storage.transaction(async tx=>{
        const p=await tx.get('pending');
        check(await prior(tx)===before&&(!parts.length?!p:
          p?.sha===sha&&p.tree===tree&&!p.sent&&JSON.stringify(p.done)===JSON.stringify(parts)));
        await tx.put('ready',{sha,tree,target,parts});
        await tx.put('head',sha);
        await tx.delete('pending');
      });
    }
  };
}
