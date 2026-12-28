// The entry module selects the target once. Requests can only match its origin.
export const certificationTarget = Object.freeze({
  origin: 'https://admin-certificacion.studiamatch.com',
  label: 'Entorno de certificación',
  project: 'qulwlgpjoqkkwzinqsjh',
  keyPin: 'b24a3c274aeda22f0819612e26763a330757175e91d2d2363a93b5aed9f8ca06',
  enabled: 'ADMIN_CERTIFICATION_ENABLED',
  originKey: 'ADMIN_CERTIFICATION_ORIGIN',
  admin: 'ADMIN_',
  supabase: 'SUPABASE_FREE_',
  sessionPrefix: 'cert:qulwlgpjoqkkwzinqsjh:',
});

export const productionTarget = Object.freeze({
  origin: 'https://admin.studiamatch.com',
  label: 'Administración',
  project: 'xwhtiqmboljkshrtviyw',
  keyPin: '996ae5c19e4e2071e6041e80bce773b1a5c572320d1cb0ce88f96ba0c0607a93',
  enabled: 'ADMIN_PRO_ENABLED',
  originKey: 'ADMIN_PRO_ORIGIN',
  admin: 'ADMIN_PRO_',
  supabase: 'SUPABASE_PRO_',
  sessionPrefix: 'pro:',
});
