# Una ficha DMC en certificación

[Operación 007](operacion-007.md) · [Servicios y transporte 008](servicios-007.md)

## Comprobación previa de 009 y 010

La integración nativa de certificación aplica [009](../db/certificacion/supabase/migrations/20261229192152_studiamatch_semilla_dmc.sql) una vez sobre 008 exacta antes de habilitar ningún par. La migración preserva las filas de origen. Conservar `CERT_VERSION` y `CERT_PANEL_VERSION` de transporte en `20261229032727`. Tras [010](../db/certificacion/supabase/migrations/20261229200357_studiamatch_piloto_tipos.sql), CI y Pages deben observar el esquema `20261229200357` dos veces consecutivas en la vista nueva. Una ruta ausente o una versión anterior no habilitan el export. El permiso editorial sigue siendo independiente.

Antes del primer tipo, cotejar fuera de Git el destino, el inventario, el recibo del corte, 28 pares inactivos, 19 con semillas, cero decisiones y esta condición de lectura privada. Si algún dato no concuerda, detenerse.

```sql
BEGIN READ ONLY;
SELECT count(*)=1 AND bool_and(
    i.slug='dmc' AND p.site_type='ecommerce' AND (i.website_url='https://dmc.pe' OR starts_with(i.website_url,'https://dmc.pe/'))
    AND NOT i.is_active AND NOT p.is_active AND p.max_courses_per_run>0
    AND jsonb_array_length(p.seed_urls)=4
    AND (SELECT count(*) FILTER (WHERE u='https://dmc.pe/categoria-producto/cursos/')=1
           AND count(*) FILTER (WHERE u='https://dmc.pe/categoria-producto/cursos')=0
           AND bool_and(u='https://dmc.pe' OR starts_with(u,'https://dmc.pe/'))
         FROM jsonb_array_elements_text(p.seed_urls) s(u))
  ) AS compatible
FROM catalogo_privado.institutions i
JOIN catalogo_privado.institution_profiles p ON p.institution_id=i.id
WHERE i.slug='dmc' OR i.website_url='https://dmc.pe' OR starts_with(i.website_url,'https://dmc.pe/');
ROLLBACK;
```

La orden de activación conserva la huella del par almacenado con barra. Tras la autorización, `pair_context` vuelve a calcular esa huella sobre el contenido original y proyecta solo en `seeds` y `profile.seed_urls` el listado `https://dmc.pe/categoria-producto/cursos`, en la misma posición. FG1 emplea esa URL sin barra en la orden, admisión y GET directo. El recibo se comprueba por lote, intento y manifiesto `job_key` que incluye la URL exacta. La ficha sigue siendo `https://dmc.pe/producto/curso-mlops-llmops`. No seguir redirecciones ni editar filas.

## Qué muestra Actions

En Catálogo para develop, abrir el trabajo de migraciones Free. Tras el único ensayo aislado de PG17 hay tres pasos con resumen propio. FG1 coteja el recibo y la propuesta, FG2 la captura con sus tres resultados y FG3 el recibo de la ronda con 404. La baja tras más de 72 horas usa historia virtual separada con reversión. Se prueban contratos con datos sintéticos. Estos pasos no consultan DMC, programan estaciones ni representan aprobaciones en destino. El segundo trabajo comprueba el contrato de fecha y el conductor compilado.

## Validar antes de una orden

Desde la raíz con Node 20.20.2, ejecutar `node --test tests/catalogo/dmc.test.mjs`. Para el DOM del runtime usar el banco local aislado, con workerd y esbuild 0.28.2 ya disponibles. Sustituir las rutas de herramientas por las locales.

```bash
WORKERD=/ruta/workerd ESBUILD="$PWD/scripts/certificacion/services/node_modules/.bin/esbuild" bash tests/catalogo/dmc/run.sh
```

La estructura de prueba es reducida y sintética. Para comprobar dos cuerpos ya obtenidos por vía autorizada usar el mismo runtime sin red. Comprobar primero ambas respuestas directas, su origen y límites. Llamar `await discover(indexBytes, ctx, seed)` y después `await courseReader(rule).normalized(detailBytes, ctx.profile, rule.url)` con el perfil y la regla revisados. La fecha completa del párrafo hermano de «Inicio del programa» debe concordar en las repeticiones y con la de la única tarjeta que tiene el enlace exacto en `a.ver-mas`, ambos marcadores de título y duración coincidente. La regla aprobada debe identificar MLOps y LLMOps. Solo una fecha DD/MM/AAAA completa identifica la edición. Los símbolos monetarios S/ se ignoran. No deducir año, modalidad o precio. El resultado de precio es consultar. Se conserva el lector ItemList y Course para los demás orígenes.

## Conductor privado

1. Antes del alta comprobar perfiles, consentimiento de lectura, red de salida, exclusiones, formato, estabilidad y permiso editorial. Aplicar solo el procedimiento de doble control actualizado para 010 si están acreditados.
2. Fijar fuera de banda `CERT_COMMAND` con la orden compacta y los cuatro controles de [una orden manual](servicios-007.md#una-orden-manual). Renovar la autorización por orden. Separar dos montajes de Manual. El ejecutor recibe únicamente `CERT_FLOW` hacia Flow, que usa `CERT_APPROVER` hacia la entrada predeterminada de Approve. El custodio independiente recibe únicamente `CERT_ORIGIN_APPROVAL` hacia la clase Origin de Approve. Sin acceso HTTP ni temporizador. Iniciar cada instancia con `instance_id` igual al job o al UUID de aprobación de origen, omitiendo params.
3. FG1 devuelve la huella de una sola candidata. Cotejar la huella exacta antes de aprobar el origen. FG2 exige la propuesta, la regla y la URL aprobadas. Revisar la ficha resultante en Admin. Guardar y publicar son actos distintos. La lectura pública exige el permiso de Site y el enlace de Pages.
4. Antes de FG3 conservar la evidencia privada de la decisión, con su captura inicial. Para esta ficha, FG2 guarda la huella bruta en `intake` y la evidencia `dmc-v1` en la etapa clasificada. En cada 200, FG3 conserva la nueva huella bruta y la huella funcional si la extracción fue inequívoca. PG comprueba el par, la URL exacta, curso, edición, zona, revisión, ronda y captura inicial. Contrasta nombre, inicio, duración, modalidad, importe y estado, descripción, tipo, contenido visible, producto y oferta. No acepta un indicador de coincidencia del cliente. Ante ambigüedad o cambio funcional, oculta la oferta. Un 200 conforme posterior no vuelve a publicar por sí solo. Las demás fichas conservan la igualdad de bytes. Por cada ronda acreditar también la clasificación de fallo masivo. Una baja por ausencia requiere otro 404/410 no masivo tras más de 72 horas de incidente vigente.
5. DENIED bloquea la entrada. BLOCKED indica que faltó evidencia. UNCONFIRMED exige conciliar. Comprobar por lectura independiente el lote y el recibo antes de decidir, sin repetir órdenes. Para detener el piloto cerrar la admisión y seguir el retorno de 007. La desactivación conserva el historial.
