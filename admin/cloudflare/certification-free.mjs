import { DurableObject } from 'cloudflare:workers';
import { sessionClass } from './admin-session.mjs';
import { directAccess } from './direct.mjs';
import { withInvitation } from './invite.mjs';
import { certificationTarget } from './targets.mjs';

export { createCertificationAccess } from './free.js';
const access = withInvitation(directAccess(sessionClass(DurableObject), undefined, certificationTarget));
export const AdminSession = access.AdminSession;
export default { fetch: access.fetch };
