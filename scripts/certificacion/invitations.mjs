// Servicio privado, separado del firmante de panel y del cliente público.
// La capacidad Auth de invitación la entrega el custodio, nunca el navegador.
import {createHash} from 'node:crypto';
import {enrolPort} from './ports.mjs';
const recipient=address=>createHash('sha256').update(address.trim().toLowerCase()).digest('hex');
const issuer='https://qulwlgpjoqkkwzinqsjh.supabase.co/auth/v1';
const uuid=s=>typeof s==='string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(s);
const now=()=>Math.floor(Date.now()/1000);

// Referencia privada del plazo de Auth contrastada fuera del portal. Nunca
// derivar el plazo de un parámetro del formulario ni presumir un valor por defecto.
function windowFor(raw,pin,ttl){
  const t=now();
  if(typeof raw!=='string'||createHash('sha256').update(raw).digest('hex')!==pin)
    throw Error('Falta acreditar el plazo de Auth');
  const cfg=JSON.parse(raw);
  if(JSON.stringify(cfg)!==raw || Object.keys(cfg).sort().join(',')!=='issuer,kind,since,ttl,until' ||
     cfg.issuer!==issuer || cfg.kind!=='invite' ||
     ![ttl,cfg.since,cfg.until,cfg.ttl].every(v=>Number.isSafeInteger(v)&&v>0) ||
     cfg.since>t || cfg.until<=t)throw Error('Plazo de invitación no vigente');
  return {authority:pin,expires:Math.min(cfg.until,t+Math.min(ttl,cfg.ttl,86400))};
}

// El canal del custodio proporciona nombre de trabajo y destinatario comprobados.
export async function reserveOwner({address,ownerPin,workName,ttl,reserve,authPolicy,policyPin}){
  const owner=recipient(address);
  if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address)||owner!==ownerPin||typeof workName!=='string')
    throw Error('Destinatario no acreditado');
  return reserve({recipient:owner,owner:ownerPin,workName,...windowFor(authPolicy,policyPin,ttl)});
}

export function invitations(connection,{inviteUserByEmail,verifiedUser,authPolicy,policyPin}){
  const execute=enrolPort(connection);
  const deadline=ttl=>windowFor(authPolicy,policyPin,ttl);
  return {
    deadline,
    async send(ticket,address){
      try{
        if(!uuid(ticket) || typeof inviteUserByEmail!=='function')return false;
        const data={ticket,recipient:recipient(address),...deadline(86400)};
        if(await execute('claim',data)!==ticket||now()>=data.expires)return false;
        // Un único envío. Ante incertidumbre el estado sending requiere conciliación.
        const {data:{user},error}=await inviteUserByEmail(address);
        if(error!==null||!uuid(user.id)||recipient(user.email)!==data.recipient||!user.invited_at)return false;
        return await execute('sent',{...data,subject:user.id})===ticket;
      }catch{return false;}
    },
    async complete(token,subject,factor,session){
      try{
        if(!uuid(subject)||!uuid(factor)||!uuid(session)||typeof token!=='string'||token.split('.').length!==3)return false;
        const {authority}=deadline(86400);
        const {data:{user},error}=await verifiedUser(token);
        const jwt=JSON.parse(Buffer.from(token.split('.')[1],'base64url'));
        const confirmed=user.factors.filter(f=>f.status==='verified');
        const proof=jwt.amr.find(a=>a.method==='totp' && Number.isSafeInteger(a.timestamp));
        if(error!==null || user.id!==subject || user.is_anonymous || user.new_email || !user.email_confirmed_at ||
           !user.invited_at || confirmed.length!==1 || confirmed[0].id!==factor || confirmed[0].factor_type!=='totp' ||
           jwt.iss!==issuer || jwt.sub!==subject || jwt.session_id!==session || jwt.aal!=='aal2' ||
           jwt.aud!=='authenticated' || jwt.role!=='authenticated'|| !Number.isSafeInteger(jwt.exp) || jwt.exp<=now() ||
           !proof || proof.timestamp>now() || proof.timestamp<=now()-300)return false;
        return uuid(await execute('complete',{subject,authority,recipient:recipient(user.email),aal:jwt.aal,
          confirmed:true,method:proof.method,verified:proof.timestamp},{token,subject,session}));
      }catch{return false;}
    }
  };
}
