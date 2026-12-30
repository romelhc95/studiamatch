// Seis canales independientes. La clave de canal nunca es un token del proveedor.
import {createHmac,timingSafeEqual,randomBytes} from 'node:crypto';
import {Buffer} from 'node:buffer';
import {check} from './contrato.mjs';

const hex=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const acts=['stage','activate'];
const parts=['services','flows','admin'];
const channel=(act,part)=>'CHANNEL_'+act.toUpperCase()+'_'+part.toUpperCase();

export function channelKey(env,act,part){
  const keys=acts.flatMap(a=>parts.map(k=>env[channel(a,k)]));
  check(keys.every(hex)&&new Set(keys).size===keys.length&&acts.includes(act)&&parts.includes(part));
  return env[channel(act,part)];
}

export function proof(key,act,component,nonce,body){
  check(hex(key)&&hex(nonce)&&typeof body==='string');
  return createHmac('sha256',Buffer.from(key,'hex')).update(
    ['sm-release-v1',act,component,nonce,body].join('\n')).digest('hex');
}

export async function open(ticket,act,component,key){
  check(hex(key));
  const nonce=randomBytes(32).toString('hex');
  const {body,mac}=await ticket.take(act,component,nonce);
  check(hex(mac)&&timingSafeEqual(Buffer.from(mac,'hex'),Buffer.from(proof(key,act,component,nonce,body),'hex')));
  return JSON.parse(body);
}
