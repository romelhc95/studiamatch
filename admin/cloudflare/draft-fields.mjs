// The structured start date, approval and publication are deliberately separate.
export const draftFields = Object.freeze({
  name: 'Nombre del curso', price_pen: 'Precio en soles', price_status: 'Estado del precio',
  mode: 'Modalidad', duration: 'Duración', description_long: 'Descripción', syllabus: 'Temario',
  target_audience: 'Dirigido a', requirements: 'Requisitos', certification: 'Certificación',
  benefits: 'Beneficios', objectives: 'Objetivos', start_date_text: 'Inicio en texto',
});
export const draftKeys = Object.freeze(Object.keys(draftFields));
