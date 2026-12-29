import { WorkerEntrypoint } from 'cloudflare:workers';
import { createHash } from 'node:crypto';
import { database,project } from './https.mjs';
import { certificationTarget } from '../../../admin/cloudflare/targets.mjs';
import { invitations } from '../invitations.mjs';

const auth='https://'+project+'.supabase.co/auth/v1';
function enrol(env){
  const db=database(env,'enrol');
  const {CERT_AUTH_POLICY:authPolicy,CERT_AUTH_POLICY_SHA256:policyPin,
    CERT_AUTH_PUBLICABLE:publicKey,CERT_AUTH_INVITE_KEY:sender}=env;
  if(typeof publicKey!=='string'||createHash('sha256').update(publicKey).digest('hex')!==certificationTarget.keyPin ||
     typeof sender!=='string'||!/^sb_secret_[A-Za-z0-9_-]{20,}$/.test(sender))throw Error('Auth sin configurar');
  async function request(address,token){
    const send=address!==null;
    const url=auth+(send?'/invite':'/user');
    const res=await fetch(url,{method:send?'POST':'GET',redirect:'error',cache:'no-store',
      credentials:'omit',signal:AbortSignal.timeout(8000),
      headers:send?{apikey:sender,'Content-Type':'application/json'}:
        {apikey:publicKey,Authorization:'Bearer '+token},
      body:send?JSON.stringify({email:address}):undefined});
    if(!res.ok||res.redirected||res.url!==url||res.headers.get('content-type')?.split(';')[0]!=='application/json')
      throw Error('Sin confirmación de Auth');
    return {data:{user:await res.json()},error:null};
  }
  const api=invitations(db,{authPolicy,policyPin,inviteUserByEmail:email=>request(email),
    verifiedUser:token=>request(null,token)});
  return {db,api};
}

// Solo servicio privado de alta. La capacidad de envío no se entrega a Admin.
export default class Enrol extends WorkerEntrypoint {
  databaseReady(){return database(this.env,'enrol').ready();}
  async ready(){
    const {db,api}=enrol(this.env);
    api.deadline(1);
    return db.ready();
  }
  deadline(ttl){return enrol(this.env).api.deadline(ttl);}
  send(ticket,email){return enrol(this.env).api.send(ticket,email);}
  complete(token,id,factor,session){return enrol(this.env).api.complete(token,id,factor,session);}
}

export { Enrol };
