# Free nueva · inventario y ensayo de importación

El único escritor previsto para la nueva Free es la integración nativa de Supabase en develop, raíz de proyecto `db/certificacion`, sin previews. Confirmar ese ámbito antes de enlazarla. No lanzar db push ni otro escritor desde Actions. No cambiar el origen de lectura de la web o Admin.

`db/certificacion/supabase/migrations` contiene los tres antecedentes intactos de 001 a 002 y la única migración nueva `20261228023127_studiamatch_version_certificacion.sql`. El manifiesto de `db/free-nueva/` separa `installed`, `native` y `proposal`. Los planes de 85 y 26 versiones continúan independientes. El control exige los archivos exactos de Git y rechaza versiones extra, omisiones o cambios de bytes. Una versión posterior requiere actualizar explícitamente el inventario, la referencia y las pruebas de transición. La ubicación antigua solo se admite al leer la base de comparación.

La nueva sentencia DO es atómica y no confirma por su cuenta la transacción del escritor. Comprueba PG17, esquema cerrado e historial previo. Solo crea una vista de versión sin dependencias de tablas, con invocador y barrera, y concede lectura a anon. No edita permisos de objetos existentes. Las tres vistas de negocio siguen vacías.

## Interpretar la clasificación de CI

En PR y push, el control de migraciones muestra la clasificación Git entre la base y el SHA de entrega, el número de archivos por grupo, el incremento y el total del historial común. Informa antes de comprobar recibos para que un bloqueo sea diagnosticable. El contador de antecedentes distingue las tres sentencias archivadas de la propuesta y del SQL aplicable.

| Cambio | Control |
|---|---|
| Código, documentación o controles | Sin versiones añadidas. Si el historial común ya contiene versiones, se sigue exigiendo el recibo correspondiente. |
| Antecedentes o propuesta | Huellas de inventario y ensayo en PG17. Cero versiones añadidas a los destinos 85/26. |
| Versión de certificación | Solo la integración nativa en nueva Free. El contador de certificación es independiente del incremento común. |
| BD común o mixto | El historial común solo puede crecer por el final. En PR se exige evidencia de revisión. En push se exige constancia posterior a la aplicación para el SHA y el árbol integrados, primero Free y después Pro. |

El control no escribe en proveedores. Con historial común vacío se conserva el comportamiento H2 anterior. Esto no certifica en vivo la base remota. Los dos trabajos existentes y las comprobaciones de Pages al abrir y cerrar la compilación permanecen obligatorios. El paso final de migraciones-free solo en push protegido de develop comprueba las huellas de CERT_NUEVA_URL y CERT_NUEVA_PUBLICABLE y consulta la versión por HTTPS. Espera dos respuestas consecutivas válidas con una sola fila. Máximo seis GET de hasta cuatro segundos, espera de cinco segundos tras 404/503 o uno para confirmar, presupuesto total de 50 segundos y límite del paso de un minuto. Una versión distinta, destino incorrecto, respuesta incompleta o fallo definitivo detienen la entrega. El GET prueba únicamente la versión visible. El control de historial completo sigue siendo independiente. Ver [migraciones](migraciones.md).

## Verificar sin aplicar

`inspectHistory(paths, read, trustedProject, observation)` en `db/free-nueva.mjs` toma rutas del árbol, lector de bytes, huella de proyecto fijada por separado y observación de lectura completa. El observador debe acreditar el destino por otro canal y recoger en el mismo corte el total, la secuencia ordenada de versión, nombre, cardinalidad y SHA-256 de la sentencia única, las tablas privadas, RLS forzada, acceso efectivo de los seis roles, RPC y contratos de vistas. Ver `snapshot` en `tests/pg17/free-nueva.mjs` para el formato PG17. En el ensayo la identidad es la huella de un clúster efímero.

Una base limpia da `initial`. Los prefijos ordenados de una a tres versiones dan `partial`. Las cuatro dan `exact` sin pendientes. Una discrepancia detiene el control. Ningún resultado autoriza escrituras. El banco usa una sentencia por versión. Antes de dar por exacto un corte externo hay que comprobar también cómo registró sus bytes el escritor.

## Reproducir

En Linux como usuario ordinario con Node 20.20.2 y PG17 en /usr/lib/postgresql/17/bin con pgcrypto, desde la raíz, ejecutar en aislamiento sin red.

```sh
node --test tests/catalogo/migraciones.test.mjs
bash tests/pg17/run.sh
```

El segundo comando incluye el ensayo nuevo. Para repetir solo esa parte usar `bash tests/pg17/free-nueva.sh`. Crea un clúster privado sin TCP y lo retira al terminar. Solo la prueba registra localmente cada sentencia en su transacción.

## Propuesta sin versión de destino

`db/free-nueva/propuesta/003_procedencia.sql` permanece fuera del escritor y exige solo el prefijo intacto hasta 002 y un laboratorio vacío de cursos. Añade dos tablas privadas de origen y ediciones. `entrada.sql` abre la transacción de carga. Las tablas temporales solo admiten las columnas indicadas. `importar.sql` verifica la huella del corte completo antes de descartar simulaciones, carga directorios antes de cursos y ediciones, comprueba el conjunto y restaura el acceso antes de confirmar. La segunda pasada coteja las filas sin reescribirlas. Crea temporales y toma bloqueos incluso al repetir. No es una sincronización incremental.

La entrada y el cotejo incluyen los 28 campos de courses en el orden de 001, también URL, modalidad, textos, importes, métricas privadas y fechas. Una URL ausente o repetida en el conjunto conservado detiene la carga. No convertir importes desconocidos en cero. El contrato conserva el valor de origen de ROI en privado y no autoriza mostrarlo.

El origen debe aportar UUID, vínculos, campos permitidos, marcas explícitas y una huella independiente. La prueba usa dos transacciones y datos ficticios. Sin UUID y fecha propios no se crea una edición. Solo se admiten pendientes y retiradas. Las vistas permanecen vacías. No transportar datos de cuentas, personas, firmas, textos libres ajenos al contrato ni volcados. Una carga real requiere revisión independiente de procedencia, minimización, ventana y retorno. El retorno del ensayo consiste en desechar el clúster.

## Detención y retorno

Ante un fallo, conservar la entrega servida y cotejar el historial y la vista por lectura. No reenviar DDL ni reescribir el historial. Antes de integrar se puede retirar el parche completo. Si la versión ya fue aplicada, conservar su archivo en el historial y someter cualquier retirada de la vista a una migración compensatoria separada y autorizada. El paso de lectura no cambia el tráfico ni confirma la publicación de un sitio.
