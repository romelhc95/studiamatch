# Free nueva · inventario y ensayo de importación

El único escritor previsto para la nueva Free es la integración nativa de Supabase en develop, raíz de proyecto `db/certificacion`, sin previews. Confirmar ese ámbito antes de enlazarla. No lanzar db push ni otro escritor desde Actions. El historial de 85/26 queda separado del origen operativo de certificación.

`db/certificacion/supabase/migrations` contiene los cuatro antecedentes intactos hasta 004 y la única migración nueva `20261228031406_studiamatch_perfiles_instituciones.sql`. El manifiesto de `db/free-nueva/` separa `installed`, `native` y `proposal`. Los planes de 85 y 26 versiones continúan independientes. El control exige los archivos exactos de Git y rechaza versiones extra, omisiones o cambios de bytes. Una versión posterior requiere actualizar explícitamente el inventario, la referencia y las pruebas de transición. La ubicación antigua solo se admite al leer la base de comparación.

La nueva sentencia DO es atómica y no confirma por su cuenta la transacción del escritor. Comprueba PG17, esquema cerrado e historial previo. Amplía la tabla privada de instituciones y crea su tabla de perfiles con RLS forzada, sin filas ni políticas. Ambas tablas imponen estado inactivo mediante restricciones. Actualiza el literal del recibo a `20261228031406` conservando su identidad y ACL. La carga de datos requiere otra autorización y queda fuera de CI. Las tres vistas de negocio siguen vacías.

## Interpretar la clasificación de CI

En PR y push, el control de migraciones muestra la clasificación Git entre la base y el SHA de entrega, el número de archivos por grupo, el incremento y el total del historial común. Informa antes de comprobar recibos para que un bloqueo sea diagnosticable. El contador de antecedentes distingue las cuatro sentencias archivadas de la propuesta y del SQL aplicable.

| Cambio | Control |
|---|---|
| Código, documentación o controles | Sin versiones añadidas. Si el historial común ya contiene versiones, se sigue exigiendo el recibo correspondiente. |
| Antecedentes o propuesta | Huellas de inventario y ensayo en PG17. Cero versiones añadidas a los destinos 85/26. |
| Versión de certificación | Solo la integración nativa en nueva Free. El contador de certificación es independiente del incremento común. |
| BD común o mixto | El historial común solo puede crecer por el final. En PR se exige evidencia de revisión. En push se exige constancia posterior a la aplicación para el SHA y el árbol integrados, primero Free y después Pro. |

El control no escribe en proveedores. Con historial común vacío se conserva el comportamiento H2 anterior. Esto no certifica en vivo la base remota. Los dos trabajos existentes y las comprobaciones de Pages al abrir y cerrar la compilación permanecen obligatorios. El paso final de migraciones-free solo en push protegido de develop comprueba las huellas de CERT_NUEVA_URL y CERT_NUEVA_PUBLICABLE y consulta la versión por HTTPS. Espera dos respuestas consecutivas válidas con una sola fila. Máximo seis GET de hasta cuatro segundos, espera de cinco segundos tras 404/503 o durante la propagación de 004, y uno para confirmar, presupuesto total de 50 segundos y límite del paso de un minuto. Solo se tolera 004 antes de la primera coincidencia de 005 y nunca sirve de confirmación. Otra versión, retroceso, destino incorrecto, respuesta incompleta o fallo definitivo detienen la entrega. El GET prueba únicamente la versión visible. El control de historial completo sigue siendo independiente. Ver [migraciones](migraciones.md).

## Conexión de certificación

La web y Admin fijan el proyecto de certificación `qulwlgpjoqkkwzinqsjh`. Las variables anteriores `CERT_FREE_*` pueden coexistir durante el cambio, pero no sustituyen a las nuevas. No configurar el navegador con claves, orígenes de Supabase, mocks o servicios locales.

| Canal | Variables y control |
|---|---|
| GitHub Actions | `CERT_NUEVA_URL` y `CERT_NUEVA_PUBLICABLE`. El paso de versión requiere 005. El trabajo de evidencia, sin checkout ni permisos, lee las columnas completas 28/3/2. Se prueba en CI que pide las mismas columnas que el lector de Pages y rechaza relaciones rotas. Un vacío exige HTTP 200, arreglo vacío y `*/0` en cada respuesta vacía. |
| Pages, compilación | Las dos anteriores, `CERT_NUEVA_KEY_SHA256`, `CERT_NUEVA_PERMISO`, `CERT_NUEVA_PERMISO_SHA256` y `CERT_NUEVA_VERSION`. URL HTTPS sin barra final. Las huellas fijas de origen y publicable se cotejan con las de `web/scripts/version-certificacion.mjs`. Mantener `CERTIFICACION_MODO=free` y `CERT_PERIMETRO=verificado`. |
| Pages, servicio | Se verifican perímetro, modo, versión y huella del permiso con el manifiesto del export. Sin identidad vigente se deniega el recurso. El navegador usa exclusivamente el catálogo estático seleccionado. |
| Admin | Seguir [acceso directo](../admin/cloudflare/README.md). Las vinculaciones de servidor no se copian desde el proyecto anterior. |

El permiso editorial debe ser independiente, UTF-8 exacto, con origin de la nueva Free, version entera positiva y plazos since y until UTC en segundos. Durante este cambio usar `approved: []`. Su versión decimal no es la versión de migración. La clave pública de lectura no proporciona autorización editorial.

Desde la raíz se conserva `sh web/scripts/pages-certificacion.sh`. El constructor comprueba CI y el árbol, confirma 005 dos veces antes de leer 28/3/2 y vuelve a verificar catálogo, versión, CI y árbol antes de entregar. Cada ronda del recibo admite hasta seis GET y 50 segundos. En condiciones normales son cuatro GET de versión y seis de catálogo. El recibo acredita esquema, no la carga de las 28 parejas privadas.

## Verificar sin aplicar

`inspectHistory(paths, read, trustedProject, observation)` en `db/free-nueva.mjs` toma rutas del árbol, lector de bytes, huella de proyecto fijada por separado y observación de lectura completa. El observador debe acreditar el destino por otro canal y recoger en el mismo corte el total, la secuencia ordenada de versión, nombre, cardinalidad y SHA-256 de la sentencia única, las tablas privadas, RLS forzada, acceso efectivo de los seis roles, RPC y contratos de vistas. Ver `snapshot` en `tests/pg17/free-nueva.mjs` para el formato PG17. En el ensayo la identidad es la huella de un clúster efímero.

Una base limpia da `initial`. Los prefijos ordenados de una a cuatro versiones dan `partial`. Las cinco dan `exact` sin pendientes. Una discrepancia detiene el control. Ningún resultado autoriza escrituras. El banco usa una sentencia por versión. Antes de dar por exacto un corte externo hay que comprobar también cómo registró sus bytes el escritor.

## Reproducir

En Linux como usuario ordinario con Node 20.20.2 y PG17 en /usr/lib/postgresql/17/bin con pgcrypto, desde la raíz, ejecutar en aislamiento sin red.

```sh
node --test tests/catalogo/migraciones.test.mjs
bash tests/pg17/run.sh
```

El segundo comando incluye el ensayo nuevo. Para repetir solo esa parte usar `bash tests/pg17/free-nueva.sh`. Crea un clúster privado sin TCP y lo retira al terminar. Solo la prueba registra localmente cada sentencia en su transacción.

Para 004 se comprueba en Git el archivo de 3840 bytes. Solo en el historial se permite también la sentencia nativa acreditada de 3838 bytes con SHA-256 `c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55`. Al añadir únicamente punto y coma y LF debe reproducir el archivo. No se normalizan otras entradas. Si el escritor registra 005 con otro tamaño, detener la carga y cotejar sus bytes por separado antes de admitir otra representación.

## Lote institucional privado de una sola entrada tras 005

La integración nativa solo instala el esquema y cambia el recibo de versión. La carga privada es posterior e independiente. `db/free-nueva/perfiles.mjs` no tiene red ni ejecutor, no se invoca desde Actions y no instala funciones. La única pareja de tablas para esta carga es `catalogo_privado.institutions` y `catalogo_privado.institution_profiles`. Siguen cerradas para la API.

### Forma del corte

Objeto con exactamente dos listas `institutions` y `profiles`, ambas de 28 objetos ordenados por el mismo UUID ascendente. Cada institución corresponde a un perfil. Rechazar el slug `h3req1-test-fixture-20261026`. Proyectar las columnas por nombre desde una sola lectura coherente del productor. Todas las claves son obligatorias, incluso si el valor es null. Usar el texto exacto `jsonb::text` de PG17 en UTF-8 sin salto final. Fijar su `encode(sha256(convert_to(corte::text,'UTF8')),'hex')` por vía independiente. Evitar recodificar con JSON.stringify, que puede cambiar espacios y decimales.

| Grupo | Campos y condiciones |
|---|---|
| Institución | id UUID, name, slug, website_url y type de texto, official_website siempre null y region texto o null. Conservar el tipo text de name en 001 para valores varchar. |
| Identidad del perfil | institution_id UUID, site_type y discovery_mode de texto. |
| Enteros int4 | catalog_max_pages, catalog_scroll_iterations, detail_wait_ms, max_courses_per_run y max_consecutive_errors. |
| Texto o null | catalog_link_selector, price_regex y duration_regex. |
| Semillas | seed_urls es un arreglo JSON. 19 perfiles con semillas y 9 con arreglo vacío. El constructor comprueba enlaces HTTP o HTTPS sin credenciales en website_url y en las semillas. |
| Otros arreglos JSON o null | catalog_url_patterns, popup_close_selectors, title_prefix_removals, title_split_separators, allowed_url_patterns, noise_patterns y url_type_rules. |
| Objetos JSON o null | section_keywords, field_defaults, section_mode_map, section_course_type_map, field_selectors, label_selectors, extraction_transforms y extraction_confidence. |
| Arreglo, objeto o null | exclusion_patterns. |

En el primer nivel de extraction_confidence y field_selectors la clave description debe contener texto si aparece. Lo mismo rige para description_label de label_selectors. Los valores se revisan también recursivamente. El filtro no ejecuta los selectores.

No incluir estados heredados, contactos, notas, secretos, código, opciones de evasión, staging ni otras tablas. Revisar de forma independiente las claves anidadas y los valores libres antes de fijar el corte. Los rechazos preventivos del constructor no certifican por sí solos la ausencia de datos sensibles. No se ejecutan los patrones ni se consultan las URL. La base añade `is_active=false` a cada fila, fuera de la proyección importada. El lote no habilita descubrimiento, extracción, publicación ni operaciones editoriales.

### Envío y conciliación tras autorización separada

1. Acreditar proyecto, versión 005, siete tablas protegidas, historial y permisos. Confirmar contexto directo postgres sin suplantación, facultades de 001, lectura privada, ventana sin otros escritores y respaldo. La identidad por esquema no distingue dos clones idénticos. Verificar el destino del conector por otro canal.
2. En memoria privada generar la sentencia única con `privateSQL(raw,pin)`. Verificar capacidad y custodia del canal, incluidas las trazas, antes de usar el campo SQL del conector de certificación. Base64 es reversible. No copiar el contenido a Git, chat, argumentos, ficheros, CI ni registros. Si no hay canal privado suficiente, detenerse sin dividir el lote.
3. El DO coteja el JSON canónico, huella y entorno, toma bloqueos y usa temporalmente el rol propietario con políticas limitadas a INSERT de filas inactivas. Primero instituciones, después perfiles. Retira esas políticas y la delegación antes de confirmar. Relee todo y contrasta la huella reconstruida. Si hay datos solo permite coincidencia exacta sin volver a insertar. Un error revierte la sentencia completa.
4. En otra conexión de lectura ejecutar exclusivamente el SELECT generado por `receiptSQL(pin)`. Exigir verified verdadero, misma huella independiente, instituciones, perfiles y pares iguales a 28, reparto 19 y 9, cero cursos y categorías, tres vistas vacías, ningún acceso nuevo. Ante acuse incierto conciliar por lectura y detenerse sin repetir la escritura. El recibo público de 005 acredita únicamente la versión de esquema.

## Propuesta histórica inactiva

La propuesta de 003 en `db/free-nueva/propuesta/` se conserva como antecedente sellado de #30. Su ensayo de regresión usa otra base sintética detenida en 002. No es parte de 005 ni de la entrada privada. No cargar cursos, categorías, ediciones, usuarios o historial.

## Detención y retorno

Ante un fallo, conservar la entrega servida y cotejar el historial y la vista por lectura. No reenviar DDL ni reescribir el historial. Antes de integrar se puede retirar el parche completo. Si la versión ya fue aplicada, conservar su archivo en el historial y someter cualquier retirada de la vista a una migración compensatoria separada y autorizada. El paso de lectura no cambia el tráfico ni confirma la publicación de un sitio.
