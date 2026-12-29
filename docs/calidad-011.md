# FG2 y revisión de excepciones en certificación

El esquema 011 automatiza solo la primera decisión de una captura acreditada. Instalarlo deja los pares inactivos. La lectura por el visitante necesita además un permiso de Site. Las vistas anónimas de tablas privadas siguen cerradas.

## Antes de admitir un lote

1. Comprobar la [instalación nativa](free-nueva.md), historial 001–010 e inventario exactos y los 28 pares inactivos sin actividad previa. 011 se ejecuta en una sentencia y conserva los contratos de transporte 008. Revisar historial e inventario tras la aplicación y comprobar dos lecturas seguidas del esquema `20261229214053`. Un marcador 010 solo es admisible durante la espera inicial. El recibo de versión por sí solo no acredita filas ni autorizaciones.
2. Preparar la regla de FG2 con los [campos y controles del piloto](operacion-007.md#autorizar-y-operar-una-pareja). Fijar de antemano institución y URL exactas, identificadores de curso, categoría y edición, slug, clasificación, zona, tema y autoridad. Usar el título esperado en `topic` para el formato de ficha. Añadir `rule.reader` según la tabla. Incluir el objeto de configuración por valor, sin carga remota de reglas.
3. Calcular `extractorPin(rule)` de `scripts/certificacion/course.mjs`. Es el SHA-256 hexadecimal del UTF-8 de `JSON.stringify(['profile-v1',rule])`. No reordenar las claves. La orden privada de alta del par admite `extractor` con ese valor y opcionalmente `auto_until` como segundos Unix en texto decimal, entre el fin de la orden y siete días desde la autorización. Ambos campos quedan cubiertos por el cotejo independiente de la orden y su conciliación. No se aceptan en el cierre. Sin permiso vigente de automatización una captura no genera una decisión automática. Una orden sin extractor conserva el recorrido manual anterior.
4. En FG1 y FG2 incluir la misma `rule` y el mismo `order.extractor`. Aprobar cada comando completo por separado, incluida la semilla cuando corresponda. El plazo de estos comandos usa milisegundos. Conservar el segundo actor para aprobar el origen entre FG1 y FG2. Cada tipo permite un solo par, una sola ficha y un solo cierre. Un acuse incierto obliga a conciliar antes de decidir. No repetir una admisión. FG3 mantiene su propia orden, sin extractor y con clasificación de fallo masivo.

| Tipo del perfil | Formato | Configuración de referencia | Evidencia |
| --- | --- | --- | --- |
| traditional_ssr | facts | [facts-es.json](../scripts/certificacion/profiles/facts-es.json) | URL canónica, título, fecha de inicio, duración, modalidad y horario. Una sesión presencial posterior se conserva en la descripción y no reemplaza el inicio. |
| spa_js_heavy | course-faq | [course-faq.json](../scripts/certificacion/profiles/course-faq.json) | Curso y edición únicos, fecha coincidente en datos estructurados y preguntas visibles, semanas, horas, sesiones y modalidad. |
| ecommerce | product-v1 | `null` | Listado, tarjeta y ficha con la evidencia de producto de 010. Una modalidad sin acreditar queda vacía. |

Los tres campos de `reader` son `type`, `format` y `config`. Las configuraciones describen los formatos que entiende el lector. Una cuarta maqueta en pruebas cambia el DOM y el horario por configuración sin ampliar los orígenes habilitados. Las restricciones de URL y la equivalencia de producto de 010 siguen vigentes. Incorporar otra familia de evidencia requiere homologación. El lector procesa el HTML recibido sin ejecutar JavaScript, seguir redirecciones ni cargar recursos. Normaliza texto y entidades en los nodos. La IA solo puede recuperar un literal de la misma ficha en las condiciones siguientes. El [modo anterior de Harvester](harvester-010.md) sigue separado de la publicación automática.

### Incorporar un perfil compatible

1. En una copia de prueba elegir el formato que corresponde al documento recibido. Para `facts`, partir de [la cuarta maqueta](../tests/catalogo/dmc/cuarta.json) y adaptar la raíz, título, resumen, selectores y rótulos de los tres hechos, convención de fecha y bloque horario. `exception` se deja nulo solo si no hay actividad presencial adicional. Los selectores admiten elementos, clases y relaciones de hijo directo. En `course-faq` fijar también el término, sesiones, semanas y horas que debe corroborar la página.
2. Ensayar con HTML reducido, canónica y título concordantes, un duplicado, una omisión y una fecha imposible. No añadir condiciones por nombre al lector. El análisis de HTML estático excluye contenido marcado como oculto e ignora elementos con estilos en línea por precaución. No evalúa CSS externo ni ejecuta scripts.
3. Tras revisar la muestra y acordar la clasificación, incluir esa configuración en la regla y volver a calcular la huella antes de solicitar el alta. No cambiar un perfil en uso. El piloto sigue limitado a una institución y un curso por tipo, las URL acreditadas, el permiso de origen y los plazos indicados arriba. Incorporar otra URL no queda autorizado por cambiar un selector.

### Motor opcional y casos de calidad

Dejar **Solo reglas** si faltan permisos, custodia o evidencia apta. Solo un administrador con MFA entra en **Administrar portal → Harvester** para elegir un proveedor y modelo autorizados y registrar el motivo antes del lote. Introducir la clave de OpenAI únicamente en su formulario privado para el primer ajuste o una sustitución, incluido un cambio de modelo. Workers AI usa su enlace de servicio y no solicita clave. No ponerla en la regla, orden, motivo, pruebas ni Git. Consultar los [requisitos de custodia](harvester-010.md#configuración-de-despliegue-separada).

En `facts`, modalidad y duración se valoran por separado.

- Un valor válido permanece intacto. Un duplicado o valor inválido queda en revisión, incluso si el resumen ofrece otra respuesta.
- Si falta el campo y el resumen contiene un único literal compatible, se revalida el lote y se envía solo ese fragmento al motor seleccionado. La agenda y la excepción presencial quedan fuera. Para dos huecos elegibles se hace una sola petición. Sin literal, con varios o con negación no se consulta por ese campo.
- La respuesta debe reproducir el literal exacto. Una abstención queda como `abstained`. Sin acuse válido queda `unconfirmed`, sin atribuir éxito al proveedor, cambiar de motor ni repetir. La procedencia se guarda por campo en `stage_result.field_sources`, con proveedor y modelo si se intentó la consulta. DMC carece de resumen elegible y mantiene la marca estricta de no uso incluso con motor configurado.
- Una incidencia sin edición muestra su motivo y el enlace exacto de la orden en la cola privada. Revisar la fuente antes de autorizar otro paso. La URL no autoriza un nuevo intento.

## Qué decide cada capa

Flow acredita la captura y transmite la huella de los bytes, la regla y las tres salidas de FG2. PostgreSQL comprueba los vínculos con la orden, los resúmenes de etapas y la coherencia entre normalización, enriquecimiento y clasificación. No descarga de nuevo el documento. Se auditan procedencia por campo, lote, política, versión y decisión. La identificación del actor FG2 no concede facultades humanas.

- Una fecha ausente, vencida en la zona local o contradictoria, la identidad insuficiente o una clasificación sin vínculo fiable impiden fabricar una ficha. Revisar la incidencia privada por institución y motivo. Un fallo técnico sin recibo confirmado se concilia por separado.
- En los siete pilares, PostgreSQL compara el valor completo con los marcadores de ausencia. Para el cotejo normaliza mayúsculas, acentos, espacios repetidos o no separables y puntuación exterior. Una categoría como «A consultar», «Sin confirmar», «None» o «nan» deja una incidencia privada de clasificación con la URL original, sin curso ni decisión. «Data» y «Nanotecnología» conservan su nombre. El precio queda fuera de esta regla.
- Con identidad y edición acreditadas, PostgreSQL evalúa nombre, institución, URL, slug, categoría, modalidad y duración. El precio es opcional y puede mostrarse como «A consultar». Un pilar corregible incompleto deja la captura pendiente con los campos señalados en Admin. Revisar el enlace de la fuente, guardar, comprobar la vista previa y confirmar la decisión con motivo, rol vigente y MFA. Guardar no publica.
- Si todos los pilares se acreditan y hay permiso vigente se insertan la observación de captura, la aprobación de la revisión inicial y su bitácora en la misma transacción. El plazo queda limitado por la política, la evidencia y el final del día de inicio en la zona de la edición. Una edición retirada o corregida no se vuelve a publicar por reingesta.

## Lectura y parada

En el [servicio de lectura](servicios-007.md) usar `CERT_MODE=editions`. El permiso privado compacto `CERT_PERMIT` conserva la opción de un par de 007. Para combinar pares usar las claves exactas `project`, `mode` con valor `approved-editions-v2` y `origins`. Admitir de una a tres entradas. Cada una requiere `institution`, `pair`, `origin`, `type`, `since`, `until`. No repetir institución, huella del par, origen HTTPS ni tipo. Fijar ventanas independientes en milisegundos dentro del permiso de compilación y aprobar el SHA-256 del conjunto exacto en `CERT_PERMIT_SHA256` por otro canal. Mantener cerrado el modo positivo si falta alguna autorización.

Site combina los cortes vigentes de una misma generación. Verifica los 28 campos internos, la revisión, la zona, la evidencia y el origen antes de proyectar. Revalida la referencia al recibir una solicitud. Una discrepancia de generación o evidencia impide entregar el conjunto. Un par cerrado aporta cero filas. Para retirar un tipo, detener órdenes, cerrar su permiso y seguir el procedimiento de baja individual sin reactivar el par. Una retirada editorial y la baja de fuente de FG3 son decisiones diferentes. Una respuesta fallida puede ocultar la oferta antes del fin de la gracia.

Antes del commit, un error de 011 revierte la sentencia completa. Después, conservar el historial y usar otra migración revisada para cualquier corrección. No instalar un cliente de esquema anterior ni aplicar un parche inverso sobre una base ya migrada.

## Pruebas aisladas

- `node --test tests/catalogo/dmc.test.mjs tests/catalogo/servicios.test.mjs tests/catalogo/harvester.test.mjs tests/catalogo/migraciones.test.mjs tests/catalogo/certificacion.test.mjs` coteja las reglas, etapas y contratos.
- `tests/catalogo/dmc/run.sh` ejecuta el lector en workerd con documentos locales. El banco convierte el año a 2099 solo para cotejar las muestras de larga vigencia de `tests/pg17/profiles011.json`.
- El trabajo de migraciones compila la cola y ejecuta el banco PG17 aislado. `tests/pg17/tipos.mjs` usa esas mismas salidas, prueba contención, decisiones, revisión firmada, los tres cortes y conservación de las otras 25 parejas. El ensayo de gracia usa historia virtual local. Ningún ensayo sirve como permiso de operación.

En otro equipo, usar una copia limpia en Linux, Node 20.20.2, workerd compatible con el [banco DOM](piloto-dmc.md#validar-antes-de-una-orden) y esbuild 0.28.2. Preparar las dependencias fijadas del repositorio y PostgreSQL 17 en un entorno desechable. Ejecutar los comandos siguientes desde la raíz, con red aislada, usuario ordinario y sin credenciales. El último banco necesita los binarios en `/usr/lib/postgresql/17/bin` y crea su propio clúster temporal. Para Docker usar los montajes del [trabajo de migraciones](../.github/workflows/catalogo.yml).

```bash
node --test tests/catalogo/harvester.test.mjs tests/catalogo/dmc.test.mjs
WORKERD="$(command -v workerd)" ESBUILD="$PWD/scripts/certificacion/services/node_modules/.bin/esbuild" bash tests/catalogo/dmc/run.sh
bash tests/pg17/compile-queue.sh tests/compiled
bash tests/pg17/free-nueva.sh
```

Comprobar las dos series de 13 casos en workerd, la URL de incidencia en el Panel, la corrección con MFA y el 200 de FG3 con motor activo. Los transportes de prueba son simulados y no requieren configurar claves.
