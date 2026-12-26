import { DurableObject } from 'cloudflare:workers';
import { sessionClass } from './admin-session.mjs';
import { directAccess } from './direct.mjs';
import { certificationTarget } from './targets.mjs';

export { createCertificationAccess } from './free.js';
const access = directAccess(sessionClass(DurableObject), undefined, certificationTarget);
export const AdminSession = access.AdminSession;
export default { fetch: access.fetch };
