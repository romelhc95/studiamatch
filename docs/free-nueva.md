# Free nueva · inventario y ensayo de importación

Los tres SQL de `db/free-nueva/` conservan los bytes registrados del catálogo inicial, las vistas de invocador y la lectura de rol Admin. No se deben ejecutar de nuevo. El manifiesto separa `installed` de `proposal`. El control de CI verifica el conjunto completo y su SHA-256 antes de excluirlo del plan anterior. Los planes de 85 y 26 versiones, sus controles y los destinos de las aplicaciones continúan independientes.

## Interpretar la clasificación de CI

En PR y push, el control de migraciones muestra la clasificación Git entre la base y el SHA de entrega, el número de archivos por grupo, el incremento y el total del historial común. Informa antes de comprobar recibos para que un bloqueo sea diagnosticable. El contador de antecedentes distingue las tres sentencias archivadas de la propuesta y del SQL aplicable.

| Cambio | Control |
|---|---|
| Código, documentación o controles | Sin versiones añadidas. Si el historial común ya contiene versiones, se sigue exigiendo el recibo correspondiente. |
| Antecedentes o propuesta | Huellas de inventario y ensayo en PG17. Cero versiones añadidas a los destinos 85/26. |
| BD o mixto | El historial común solo puede crecer por el final. En PR se exige evidencia de revisión. En push se exige constancia posterior a la aplicación para el SHA y el árbol integrados, primero Free y después Pro. |

El control no escribe en proveedores. Con historial común vacío se conserva el comportamiento H2 anterior. Esto no certifica en vivo la base remota. Los dos trabajos existentes y las comprobaciones de Pages al abrir y cerrar la compilación permanecen obligatorios. No conectar la nueva Free sin su propio canal de evidencia. Ver [migraciones](migraciones.md).

## Verificar sin aplicar

`inspectHistory(paths, read, trustedProject, observation)` en `db/free-nueva.mjs` toma rutas del árbol, lector de bytes, huella de proyecto fijada por separado y observación de lectura completa. El observador debe acreditar el destino por otro canal y recoger en el mismo corte el total, la secuencia ordenada de versión, nombre, cardinalidad y SHA-256 de la sentencia única, las tablas privadas, RLS forzada, acceso efectivo de los seis roles, RPC y contratos de vistas. Ver `snapshot` en `tests/pg17/free-nueva.mjs` para el formato PG17. En el ensayo la identidad es la huella de un clúster efímero.

Una base limpia da `initial`. Solo 001 o 001 seguida de 001b dan `partial`. Las tres dan `exact` sin pendientes. Una discrepancia detiene el control. Ningún resultado autoriza escrituras. La lectura real del proyecto queda fuera de este lote.

## Reproducir

En Linux como usuario ordinario con Node 20.20.2 y PG17 en /usr/lib/postgresql/17/bin con pgcrypto, desde la raíz, ejecutar en aislamiento sin red.

```sh
node --test tests/catalogo/migraciones.test.mjs
bash tests/pg17/run.sh
```

El segundo comando incluye el ensayo nuevo. Para repetir solo esa parte usar `bash tests/pg17/free-nueva.sh`. Crea un clúster privado sin TCP y lo retira al terminar. Solo la prueba registra localmente cada sentencia en su transacción.

## Propuesta sin versión de destino

`propuesta/003_procedencia.sql` exige el historial completo y un laboratorio vacío de cursos. Añade dos tablas privadas de origen y ediciones. `entrada.sql` abre la transacción de carga. Las tablas temporales solo admiten las columnas indicadas. `importar.sql` verifica la huella del corte completo antes de descartar simulaciones, carga directorios antes de cursos y ediciones, comprueba el conjunto y restaura el acceso antes de confirmar. La segunda pasada coteja las filas sin reescribirlas. Crea temporales y toma bloqueos incluso al repetir. No es una sincronización incremental.

La entrada y el cotejo incluyen los 28 campos de courses en el orden de 001, también URL, modalidad, textos, importes, métricas privadas y fechas. Una URL ausente o repetida en el conjunto conservado detiene la carga. No convertir importes desconocidos en cero. El contrato conserva el valor de origen de ROI en privado y no autoriza mostrarlo.

El origen debe aportar UUID, vínculos, campos permitidos, marcas explícitas y una huella independiente. La prueba usa dos transacciones y datos ficticios. Sin UUID y fecha propios no se crea una edición. Solo se admiten pendientes y retiradas. Las vistas permanecen vacías. No transportar datos de cuentas, personas, firmas, textos libres ajenos al contrato ni volcados. Una carga real requiere revisión independiente de procedencia, minimización, ventana y retorno. El retorno del ensayo consiste en desechar el clúster.
