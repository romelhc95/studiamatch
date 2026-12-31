# Certificación · fuentes 017

La migración exige el historial e inventario exactos de 016, los 28 pares inactivos, sin ejecución ni fuentes de rutina y sin piloto anterior iniciado. Revisar estos requisitos antes del merge. La instalación no carga fuentes, ejecuta trabajos ni autoriza publicación. Mantener los calendarios apagados.

## Entrega

1. Preparar el lector privado de BD de esta revisión, conservando los vínculos y la custodia del ámbito release. Debe leer el esquema 017 con el inventario correspondiente mediante sm_release. Mantener HTTPS 008. El marcador de transporte y el identificador de protocolo service-016 no son la versión del esquema.
2. Coordinar el relevo del lector con la migración nativa. El lector anterior no acepta 017 y el nuevo no acepta 016. Evitar tomar una entrega con el lector equivocado. No cambiar la cabecera del diario. El receptor conserva las comprobaciones de CI y del paquete. Pages solo puede observar 016 mientras espera propagación, antes de exigir dos lecturas de 017. Los inspectores nocturnos, si se utilizan, también deben corresponder a 017.
3. Verificar el cierre de la entrega, la página de certificación y su permiso vigente. El Worker de certificación responde en https://certificacion.studiamatch.com/piloto/instituciones.json sin cookies, autenticación ni parámetros. Sirve únicamente un ItemList de DMC, DataPath y UTEC. Las URL raíz incluyen la barra canónica. No existe archivo bajo public ni se instala una ruta en Pro.
4. Antes de habilitar datos, contrastar los cuatro orígenes en PUBLIC_ORIGINS y las cinco direcciones exactas en PERMITTED_URLS, incluido el directorio. Verificar los dos disparadores manuales y que no haya un turno pendiente. La activación y la retirada de datos corresponden al custodio, fuera del repositorio.

## Capturas privadas

La selección y el perfil entregado a FG2 y FG3 usan la misma proyección. La comprobación de pair_hash se sigue haciendo sobre la institución y el perfil originales, sin is_active. DMC exige cuatro semillas inequívocas, corrige únicamente el índice /categoria-producto/cursos/ y admite la ficha /producto/curso-mlops-llmops. UTEC agrega /cursos/programa-en-python al perfil SSR autorizado cuando falta. Ambas excepciones requieren una regla de la misma institución y publish_until nulo. DataPath mantiene /rutas/bootcamp-data-engineer. No se escribe en los perfiles.

Un turno manual de FG1 debe reconocer las tres existentes sin altas. Con tres fuentes no directorio, FG2 admite un origen por turno. Ejecutar tres turnos distintos y conciliar cada cierre. La captura del índice DMC precede a su ficha en el mismo turno. La modalidad ausente queda en revisión. FG3 solo observa fichas calificadas y compara hash y campos. No confundir current con permiso de publicación. La gracia de más de 72 horas no cabe en las 24 horas del ensayo. La cuota diaria cambia a medianoche de Lima y la caducidad no elimina filas.

Ante error o acuse incierto detener, conciliar sin reenviar y deshabilitar por recibo cuando no haya trabajo en vuelo. No borrar historia ni modificar perfiles. Una migración ya confirmada requiere una nueva migración revisada para revertir el esquema. El rollback ensayado cubre el fallo dentro de la transacción.

## Reproducción

Usar el montaje PG17 de catalogo.yml con la cola compilada. tests/pg17/https.mjs comprueba 016→017, reversión y transporte. tests/pg17/sources.mjs usa el Worker de directorio, FG1 y la RPC firmada en PG local. La cuarta institución solo se añade a la respuesta de prueba. Los campos normalizados de FG2 y FG3 son sintéticos. tests/catalogo/delivery.mjs rechaza el inventario 016 y comprueba la promoción sin cuentas reales.
