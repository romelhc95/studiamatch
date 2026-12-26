import { DurableObject } from 'cloudflare:workers';
import { sessionClass } from './admin-session.mjs';
import { directAccess } from './direct.mjs';
import { productionTarget } from './targets.mjs';

const access = directAccess(sessionClass(DurableObject), undefined, productionTarget);
export const AdminSession = access.AdminSession;
export default { fetch: access.fetch };
