import { DurableObject } from 'cloudflare:workers';
import { sessionClass } from './admin-session.mjs';

export { default } from './worker.mjs';
export const AdminSession = sessionClass(DurableObject);
