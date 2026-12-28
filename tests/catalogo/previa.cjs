// El ensayo usa el mismo compilador y exige el perfil de laboratorio.
require('node:assert/strict').equal(process.env.STUDIAMATCH_BUILD_TARGET,'local-ediciones');
require('../../admin/cloudflare/compilar-previa.cjs');
