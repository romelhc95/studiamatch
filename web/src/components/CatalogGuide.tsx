export function CatalogGuide() {
  return <div className="mx-auto grid max-w-5xl gap-6 px-6 py-12 text-left md:grid-cols-2">
    <section id="como-funciona" tabIndex={-1} className="scroll-mt-24 rounded-2xl bg-white p-6">
      <h2 className="mb-2 text-xl font-semibold">Cómo funciona</h2>
      <p>Cuando haya programas disponibles, usa los filtros para buscar y compara hasta tres opciones. Abre cada ficha para consultar la fecha y los requisitos de la edición.</p>
    </section>
    <section id="instituciones" tabIndex={-1} className="scroll-mt-24 rounded-2xl bg-white p-6">
      <h2 className="mb-2 text-xl font-semibold">Para instituciones</h2>
      <p>Revisamos la ficha oficial de cada programa antes de publicarlo. Mantén al día las fechas, la modalidad, el precio y los requisitos en el sitio de tu institución.</p>
    </section>
  </div>;
}
