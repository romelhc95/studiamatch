// The entry module selects the target once. Requests can only match its origin.
export const certificationTarget = Object.freeze({
  origin: 'https://admin-certificacion.studiamatch.com',
  label: 'Entorno de certificación',
  project: 'aqrldlmlszjtgpqiegaa',
  keyPin: 'bc89c56f7be832ba31cc7082eeebc0c52d2750a0c075fe3c685862c5274d65a8',
  enabled: 'ADMIN_CERTIFICATION_ENABLED',
  originKey: 'ADMIN_CERTIFICATION_ORIGIN',
  admin: 'ADMIN_',
  supabase: 'SUPABASE_FREE_',
  sessionPrefix: '',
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
