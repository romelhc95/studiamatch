import { DurableObject } from 'cloudflare:workers';
import { sessionClass } from './admin-session.mjs';
import { directAccess } from './direct.mjs';
import { withInvitation } from './invite.mjs';
import { certificationTarget } from './targets.mjs';

import { boundPanel } from './panel.mjs';
export { createCertificationAccess } from './free.js';
const access = withInvitation(directAccess(sessionClass(DurableObject), request => fetch(request), certificationTarget, boundPanel));
export const AdminSession = access.AdminSession;
export default { fetch: access.fetch };
