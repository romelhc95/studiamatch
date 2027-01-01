import {activeMandate} from './reconcile.mjs';
import {recovery} from './recovery.mjs';
import {prepare,queue} from './prepare.mjs';
import {check,revision,whole} from './contrato.mjs';

// Un registro por destino. La reserva se confirma antes de llamar al vínculo
// de publicación. Solo una lectura independiente permite mover la cabecera.
export function publisher(storage,env,packet,resuming=false,grant,mandate){
  const target=env.TARGET;
  let prepared;
  const phase=mandate?'continue':'promote';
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
    async preflight(release,run,changes,parent){
      check(target==='certification'&&release.target===target&&revision(release.sha)&&
        revision(release.tree)&&await prior(storage)===release.before&&!await storage.get('pending'));
      const parts=['database','services','flows','admin'];
      for(const k of parts)check(port(k)&&typeof port(k).preflight==='function'&&
        typeof port(k).effective==='function'&&(k==='database'||typeof env['ACTIVATE_'+k.toUpperCase()]?.activate==='function'));
      check(whole(run)&&packet?.sha===release.sha&&packet.tree===release.tree&&packet.before===parent&&(packet.before===release.before||recovery(packet.before,release.before))&&
        typeof env.DATABASE.observe==='function'&&parts.slice(1).every(k=>typeof port(k).inspect==='function'&&typeof env['STAGE_'+k.toUpperCase()]?.stage==='function'));
      if(!resuming){
        await storage.transaction(async tx=>{
          check(!await tx.get('staging')&&!await tx.get('pending')&&await prior(tx)===release.before);
          await tx.put('staging',{...release,run,parent,proof:packet.proof,until:Date.now()+135000});
          await tx.delete('checked');
          for(const k of parts.slice(1))await tx.delete('receipt-'+k);
        });
        await prepare(storage,env,release,packet,changes);
        return false;
      }
      const stage=await storage.get('staging'),profile=await storage.get('profile');
      const until=mandate?.until??stage.until;
      if(mandate)check(env.RECOVER_SHA===release.sha&&mandate.cut===profile.CUT_SHA256&&
        JSON.stringify(mandate.original)===JSON.stringify(stage));
      check(packet.proof&&JSON.stringify(stage.proof)===JSON.stringify(packet.proof)&&
        stage.run===run&&stage.parent===parent&&stage.sha===release.sha&&Date.now()<until&&
        profile.CUT_SHA256===await storage.get('checked')&&await storage.get('loading')===phase);
      prepared={...release,until,cut:profile.CUT_SHA256,profile};
    },
    async reserve(request){
      const {component,sha,tree}=request;
      check(request.target===target&&revision(sha)&&revision(tree)&&port(component));
      if(target==='certification')check(prepared?.sha===sha&&prepared.tree===tree&&prepared.before===request.before);
      return storage.transaction(async tx=>{
        if(target==='certification'){
          const stage=await tx.get('staging');
          check(stage?.sha===sha&&stage.tree===tree&&stage.before===request.before&&
            (mandate?(await activeMandate(tx,env,sha))?.until:stage.until)===prepared.until&&
            Date.now()<prepared.until&&await tx.get('loading')===phase&&
            await tx.get('checked')===prepared.cut);
        }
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
      if(target==='certification')await env['ACTIVATE_'+request.component.toUpperCase()].activate(
        grant('activate',{request,pin:prepared.cut,profile:prepared.profile,until:prepared.until}));
      else await port(request.component).publish(request);
    },
    async effective(scope,component){
      check(scope===target);
      const cut=target==='certification'?await port(component).effective(prepared.profile):await port(component).effective();
      if(target==='certification')check(cut.cut===prepared.cut);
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
      if(target==='certification'){
        check(prepared?.sha===sha&&prepared.tree===tree&&prepared.before===before&&parts.includes('flows'));
        await storage.put('closing',{sha,tree,target,parts,proof:packet.proof,cut:prepared.cut});
        return queue(storage,mandate?'seal':'close');
      }
      await storage.transaction(async tx=>{
        const p=await tx.get('pending');
        check(await prior(tx)===before&&(!parts.length?!p:
          p?.sha===sha&&p.tree===tree&&!p.sent&&JSON.stringify(p.done)===JSON.stringify(parts)));
        await tx.put('ready',{sha,tree,target,parts,cut:null});
        await tx.put('head',sha);
        await tx.delete('pending');
      });
    }
  };
}
