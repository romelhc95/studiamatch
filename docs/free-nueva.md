# Free nueva · inventario y ensayo de importación

El único escritor previsto para la nueva Free es la integración nativa de Supabase en develop, raíz de proyecto `db/certificacion`, sin previews. Confirmar ese ámbito antes de enlazarla. No lanzar db push ni otro escritor desde Actions. El historial de 85/26 queda separado del origen operativo de certificación.

`db/certificacion/supabase/migrations` contiene los cuatro antecedentes intactos hasta 004 y ocho migraciones nativas, `20261228031406_studiamatch_perfiles_instituciones.sql` (005), `20261228045454_studiamatch_flujo_privado.sql` (006), `20261228144341_studiamatch_operacion_certificacion.sql` (007), `20261229032727_studiamatch_transporte_https.sql` (008), `20261229192152_studiamatch_semilla_dmc.sql` (009), `20261229200357_studiamatch_piloto_tipos.sql` (010), `20261229214053_studiamatch_calidad.sql` (011) y `20261230023941_studiamatch_horarios.sql` (012). Para aplicar 007 se requiere primero el corte institucional cerrado de 006. Consultar [operación de certificación](operacion-007.md). El manifiesto de `db/free-nueva/` separa `installed`, `native` y `proposal`. Los planes de 85 y 26 versiones continúan independientes. El control exige los archivos exactos de Git y rechaza versiones extra, omisiones o cambios de bytes. Una versión posterior requiere actualizar explícitamente el inventario, la referencia y las pruebas de transición. La ubicación antigua solo se admite al leer la base de comparación.

009 conserva los bytes y los permisos de las ocho migraciones anteriores. Reemplaza únicamente la proyección interna de `pair_context` y crea la vista de versión de esquema con una fila literal, invocador, barrera y solo SELECT anónimo. El observador debe añadir `layout.anonSchemaMarker` con el mismo cotejo de permisos que `anonMarker` en la vista nueva. Las cinco entradas HTTPS siguen validando `studiamatch_version_certificacion` con el literal de 008. Consultar [comprobaciones para el piloto](piloto-dmc.md).

012 exige el historial e inventario exactos de 011. Es la versión vigente del esquema, `20261230023941`. Conserva el transporte 008, los perfiles y la configuración de motores. Ver [horarios semanales y transición](horarios-012.md). La guía de calidad describe el paso previo de 010 a 011.

011 exige 010 exacta y el piloto sin actividad. Añade la [política de calidad y revisión](calidad-011.md) sin activar perfiles ni otorgar permisos nuevos. El marcador del esquema pasa a `20261229214053`.

010 requiere 009 exacta, 28 pares inactivos y ningún evento, lote, propuesta de origen, captura o curso anterior. Comprueba el historial y el inventario antes de sustituir el límite global por uno por tipo. El recibo de esquema pasa a `20261229200357`. Conserva 28 tablas privadas, RLS forzada, las cinco RPC de transporte 008, permisos y perfiles. No inicia trabajos ni solicita una inferencia. Consultar [órdenes y parada selectiva](operacion-007.md#autorizar-y-operar-una-pareja).

Cada versión nueva es una sola sentencia DO para PG17 y deja la confirmación al escritor. 005 amplía la tabla privada de instituciones y crea su tabla de perfiles con RLS forzada, sin filas ni políticas. Ambas tablas imponen estado inactivo mediante restricciones. Actualiza el literal del recibo a `20261228031406` conservando su identidad y ACL. La carga de datos requiere otra autorización y queda fuera de CI. Las tres vistas de negocio siguen vacías.

006 exige las cinco versiones anteriores íntegras y las siete tablas privadas vacías bajo bloqueo. Antes de integrar, verificar la identidad de destino y el prefijo instalado por un canal independiente. La propia 006 contrasta la huella del inventario tras 005. La instalación comprueba la matriz de roles, sus vínculos y los objetos de aplicación. Usa temporalmente los dos propietarios existentes, retira los dos vínculos temporales y comprueba su restitución. Cambia el literal a `20261228045454` al final de la transacción. La comprobación de cierre incluye ese literal. Ante cualquier discordancia revierte el lote entero.

Con el esquema de 005 cotejado bajo bloqueo, 006 retira solo los contadores privados `courses.view_count` y `comparison_count` con RESTRICT. Una dependencia o un error revierte toda la sentencia, incluida la retirada. La vista de 001b mantiene sus 28 posiciones con ambos NULL tipados. Las 24 tablas suman 241 columnas vivas. Salario y ROI se conservan para el adaptador de origen. La revisión excluye ROI. No aplicar estas versiones sobre un 005 anterior ni reutilizar autorizaciones, datos serializados o huellas de un corte anterior.

| Área privada | Relaciones nuevas |
|---|---|
| Descubrimiento, operación y recibos | `fg1_institution_candidate`, `flow_control`, `flow_batch`, `flow_attempt`, `flow_receipt`, `source_proposal` |
| Recepción, etapas y revisión | `intake`, `stage_result`, `course_state`, `edition`, `revision` |
| Evidencias y decisiones | `observation`, `decision`, `editorial_log` |
| Admin | `admin_privado.access_audit`, `admin_privado.information_requests`, `admin_privado.notification_outbox` |

Las 24 tablas privadas quedan con RLS forzada. Las 14 funciones de catálogo son de invocador. Se mantienen las cinco políticas de 002 y se añade una para auditoría. La construcción de la FK y los disparadores de contacto utiliza temporalmente USAGE, REFERENCES y EXECUTE entre propietarios dentro del DO. La instalación revoca estos permisos y comprueba el inventario antes de confirmar. No añade una política de acceso a solicitudes. La administración preexistente de plataforma conserva sus facultades. La futura bandeja deberá exigir sesión, segundo factor y rol Admin vigente en el servidor, con otra revisión de su autorización.

## Rol y membresías en 006

002 permanece intacta. Hasta 005 se cotejan sus dos funciones y cinco políticas originales. En 006 se conserva el OID, la firma, el dueño y la ACL de la RPC. El verificador exige las cuatro funciones y seis políticas del nuevo contrato, además del inventario completo. Nadie obtiene acceso adicional desde la API.

- La RPC comprueba la doble firma y el sujeto AAL2. Bajo READ COMMITTED serializa la lectura de membresías con sus cambios y revalida los plazos. El éxito consume el nonce y registra un evento `rol_admin` en la misma transacción. La huella es SHA-256 de los bytes UTF-8 de la entrada firmada de payload, incluido el nonce. No depende del identificador local del Worker. El límite es el menor de expiración del JWT, emisión más 60 segundos y vencimiento de la clave. Una solicitud válida sin rol puede consumir nonce sin producir evento. El evento acredita una resolución favorable de rol, no la visualización de una página.
- Solo el propietario aislado puede insertar eventos de rol y baja física con la política `audit_emit`. La cascada requiere eliminación anidada, FK validada sobre el par exacto y ausencia efectiva del padre. Primero actúa `verify_parent`, cuyo disparador privado verifica el padre con la lectura ya disponible para postgres. Después actúa `z_record_parent` con la autoridad del propietario de membresías. No se concede lectura de Auth al propietario ni se instalan disparadores en Auth. Si falla el registro, la baja se revierte.
- El [operador de membresía](../db/free-nueva/membresia.mjs) es SQL privado sin transporte. Su SHA está fijado por el manifiesto. El custodio externo debe identificar al operador, verificar el proyecto y obtener la aprobación independiente antes de reservar la orden. Sus comprobaciones no se sustituyen por variables de sesión. Solo se admite el administrador directo postgres no superusuario en una transacción corta READ COMMITTED. La aplicación nunca recibe estas facultades.

### Contrato privado para revisión

El custodio de confianza proporciona por parámetros locales a la transacción `sm.membership_order` (JSON UTF-8 sin claves repetidas), `sm.approval` (SHA-256 de esos bytes aprobado por separado), `sm.operator` (huella de operador acreditado distinta del sujeto) y `sm.expected_target` (testigo independiente). El testigo usa SHA-256 de los campos `studiamatch-cert-v2`, nombre del clúster, base y OID de signing_keys separados por barra vertical. Es un cotejo adicional, siempre se requiere autenticar el destino por separado.

Cada orden fija `action`, `id` (huella de orden única), `subject` (huella del UUID), `operator`, `target`, `since` y `until` (segundos Unix, inicio incluido, final excluido, máximo 300 segundos). Las huellas son 64 caracteres hexadecimales minúsculos. Para `alta` se añaden las huellas `email`, `factor` y `session` de la dirección exacta, UUID de factor y UUID de sesión. Se cotejan correo confirmado, cuenta apta, TOTP verificado, AAL2 y constancia TOTP de esa sesión reciente tanto antes como después del cambio. No hay selección por antigüedad ni alta de Auth. Para `suspension` o `retirada` se exige en su lugar `receipt`, huella de la versión física observada por el custodio con `rowReceipt` sobre la fila exacta. Una sustitución invalida la referencia.

En las dos acciones de baja se exige además un `mode` dentro del JSON aprobado. El alta conserva su formato sin modo. El custodio debe conservar los bytes aprobados para identificar el modo, el relevo o el evento que autorizó el cambio al cotejar `approval_hash`. Cada decisión usa una orden nueva, con su propio identificador y aprobación. Cambiar el modo invalida la aprobación anterior.

| Modo | Acción | Evidencia adicional a la referencia física del sujeto |
|---|---|---|
| `ordinaria` | Suspender o retirar una fila activa | `successor` (huella del UUID del relevo), `successor_receipt` (su rowReceipt) y `session` (huella del UUID de su sesión). Se exige otro Admin activo y ready, correo confirmado sin cambio pendiente, identidad apta, TOTP verificado y sesión AAL2 vigente con evidencia TOTP de ese factor. Se cotejan bajo el bloqueo de membresías antes y después del cambio. |
| `ordinaria` | Retirar una fila ya suspendida | Solo `receipt` de la fila inactiva, sin los campos de relevo. No reduce los activos. |
| `emergencia` | Suspender una fila activa | Decisión expresa de contingencia con `receipt`, sin relevo. Permite dejar cero activos. Requiere otra orden para retirar después la fila suspendida. |
| `retorno` | Deshacer el alta de una fila activa intacta | `alta_event`, SHA-256 del texto UUID del evento de alta. Debe pertenecer al mismo sujeto y a la misma transacción de creación de la fila vigente (xmin). Si se perdió esa correspondencia, detenerse y conciliar. No sirve un evento anterior tras otra alta. |

La continuidad ordinaria presupone la vigencia observable en Auth en ambas lecturas. La sesión debe existir, estar ligada al factor y no tener vencimiento alcanzado. El requisito de antigüedad inferior a cinco minutos sigue siendo específico del alta. Una baja física externa por Auth puede retirar al último administrador y conserva el evento de cascada. El operador no bloquea cambios externos en Auth ni garantiza que el otro administrador esté conectado al panel.

El operador bloquea membresías, limita las políticas temporales a la acción y al sujeto y revoca el vínculo SET dentro del mismo DO. Cambia exactamente una fila, registra el operador, orden, aprobación y sujeto por huella, y coteja el inventario restaurado. Si el acuse es incierto, solo conciliar por lectura nueva de fila y evento, sin reenviar. Una modificación posterior requiere otro permiso y orden, no se borra auditoría. La suspensión conserva la fila inactiva. Una nueva alta requiere retirada previa y acreditación nueva.

Primero suspender o retirar la membresía y confirmar la transacción. Después cerrar las sesiones de panel y Auth mediante los canales autorizados, antes de deshabilitar la identidad. El panel rechaza y cierra la sesión al revalidar un rol ausente. No hay cierre remoto proactivo aquí. Si alguien marca externamente una baja lógica en Auth sin suspender la membresía, un JWT aún aceptado por Auth puede conservar acceso. La lectura de Auth no inmoviliza cambios externos. La protección frente a un administrador privilegiado que altera el esquema, la custodia y el canal de autorización están fuera de este contrato.

`tests/pg17/ca4.mjs` se ejecuta mediante `free-nueva.sh` en un clon temporal de la 006 vacía. Los dobles de Auth, las dos identidades y el material sintético existen solo en el clúster de ensayo. Ninguna fila de auditoría se siembra manualmente.

## Lotes, admisión y evidencia

Para reanudar un lote se conserva el manifiesto del mismo origen y se consultan los recibos por ítem. Los intentos registrados siguen consumiendo presupuesto. La ausencia de control equivale a pausa. 005 prohíbe activar institución y perfil. Un lote en marcha requiere que ambos estén habilitados. Esto deja la operación cerrada hasta otra decisión. Cada intento bloquea el lote y vuelve a comprobar estación, circuito, perfil, plazo y origen autorizado. La propuesta FG1 nace sin aprobación. Desde su recibo permite una única aprobación posterior por un actor distinto, conservando la identidad, los campos originales y la huella. Un lote terminado permite consultar recibos y revisar la captura guardada. Impide insertar intentos o rondas de vigilancia. Los adaptadores deberán acreditar las identidades de ambos actores, el reloj de captura y la procedencia.

La primera admisión exige clasificación completa, categoría, procedencia, captura y permiso vigentes. Puede completar una ficha inicialmente pendiente. La baja terminal bloquea otra admisión. Guardar y admitir no publican. En la evidencia inicial, `observed_at` y `observed_digest` corresponden a la fecha y huella originales del 200 de FG2. La FK de `digest` identifica por separado el contenido guardado de esa edición. Se cotejan el recibo, actor, URL, fecha acreditada y los vencimientos. Guardar no genera una comprobación HTTP.

La aprobación privada de cada edición exige una captura FG2 con 200, fecha acreditada, revisión, huella y vigencia. Guardar no publica. `agreed` conserva el acuerdo vigente aunque haya un borrador posterior. `evidence_current` deja de considerar apta la evidencia al primer fallo de la misma fuente y URL. El último 200 de vigilancia debe seguir vigente para la lectura y para solicitar información. La vigilancia continúa mientras el acuerdo siga vigente. Tras esperar bloqueos se vuelve a cotejar el plazo de la decisión con el reloj del servidor antes de dar de baja la fuente. Un 503 por sí solo no inicia ni borra el plazo. Solo una ronda nueva con 404 o 410 más de 259200 segundos después del primer 404 o 410, sin fallo masivo y con el mismo conjunto de aprobaciones, produce baja en `course_state`, evento y recibo juntos. Un 200 concordante reinicia la gracia sin republicar. Las fechas de la misma URL comparten esa baja. Una retirada editorial afecta a la edición exacta.

## Solicitar información · servicio de certificación cerrado por defecto

La ficha comparte `InformationRequest` con la vista previa de la revisión. Solo pide correo y consentimiento explícito sin premarcar. La previa usa `nativeTabs` en HTML privado sin hidratación ni acciones de red. Mantener fuera de la ficha los controles editoriales, CSP sin scripts, enlaces desactivados y respuesta privada sin caché. No publicar el borrador ni generar una referencia de solicitud para él.

El export de certificación incorpora una referencia SHA-256 opaca por permiso individual. El Worker contrasta el manifiesto, el entorno, la vigencia civil y el plazo de la oferta al recibir el POST de mismo origen a `/api/informacion`. Recibe exclusivamente JSON compacto con `reference`, `email` y `consent` igual a `informacion-v1`, hasta 1024 bytes, sin cookies ni autorización del visitante. La referencia la conoce el visitante y por sí sola no concede permisos. No registrar el cuerpo ni parámetros SQL o mensajes del transporte. El estado 201 confirma el registro y no acredita entrega de correo.

### Puertos pendientes de autorización

- Tras 008, vincular únicamente el servicio descrito en [operación de certificación](operacion-007.md) a `INFORMATION`. La cuota compartida se consume antes de registrar. El lector contrasta el permiso, la ficha, la evidencia, la edición y la decisión contra PostgreSQL. El adaptador de laboratorio information-store.mjs de 006 no dispone de permisos directos sobre tablas.
- `query(sql,params)` es un ejecutor privado de consultas fijas y parametrizadas. Cada llamada requiere una transacción corta READ COMMITTED y solo devuelve filas después del COMMIT. Las consultas no son un contrato HTTP. Los permisos de los servicios se limitan a funciones privadas. El Worker desplegable queda cerrado si falta el puerto o la configuración de correo. Las tablas mantienen RLS forzada. No usar las credenciales de la API pública.
- `request_information` valida bajo el bloqueo compartido con retiros y vigilancia. Deduplica por decisión y correo. La misma transacción registra consentimiento y encola dos eventos. El plazo termina como máximo al vencer la oferta o a las 24 horas. Ante acuse de registro incierto conciliar primero. La función `dispatchInformation` reclama únicamente eventos `queued` todavía vigentes, vuelve a validar en PG y espera la reserva confirmada antes de cada intento. Si queda uno pendiente, se puede llamar de nuevo desde el consumidor privado por el mismo UUID. Un retiro posterior a la reserva no anula un envío ya iniciado.
- `RESEND_API_KEY`, `INFORMATION_FROM` e `INFORMATION_ADMIN` son valores exclusivamente de servidor. Nunca en el build, navegador o repositorio. POST fijo a `https://api.resend.com/emails`, sin redirecciones ni SMTP de Auth. Una dirección por aviso. Clave de idempotencia `information/<uuid de solicitud>/<admin o requester>` asociada al único evento de esa pareja. Se conserva la huella del acuse. `sending` sin confirmación y `uncertain` requieren conciliación sin reenvío automático. No reutilizar una clave al vencer la ventana.
- `admin/cloudflare/information-queue.mjs` admite solo sesión vigente de Admin AAL2 con la misma identidad antes y después de la lectura. Devuelve hasta veinte contactos pendientes con su programa para incluirlos en el panel privado. El contrato firmado de lectura, el montaje del panel, la retención de los contactos, la política de cuotas y la autorización de tratamiento y envío siguen pendientes. Sin nueva ruta administrativa.

## Interpretar la clasificación de CI

En PR y push, el control de migraciones muestra la clasificación Git entre la base y el SHA de entrega, el número de archivos por grupo, el incremento y el total del historial común. Informa antes de comprobar recibos para que un bloqueo sea diagnosticable. El contador de antecedentes distingue las cuatro sentencias archivadas de la propuesta y del SQL aplicable.

| Cambio | Control |
|---|---|
| Código, documentación o controles | Sin versiones añadidas. Si el historial común ya contiene versiones, se sigue exigiendo el recibo correspondiente. |
| Antecedentes o propuesta | Huellas de inventario y ensayo en PG17. Cero versiones añadidas a los destinos 85/26. |
| Versión de certificación | Solo la integración nativa en nueva Free. El contador de certificación es independiente del incremento común. |
| BD común o mixto | El historial común solo puede crecer por el final. En PR se exige evidencia de revisión. En push se exige constancia posterior a la aplicación para el SHA y el árbol integrados, primero Free y después Pro. |

El control no escribe en proveedores. Con historial común vacío se conserva el comportamiento H2 anterior. Esto no certifica en vivo la base remota. Los dos trabajos existentes y las comprobaciones de Pages al abrir y cerrar la compilación permanecen obligatorios. El paso final de migraciones-free solo en push protegido de develop comprueba las huellas de CERT_NUEVA_URL y CERT_NUEVA_PUBLICABLE y consulta la versión por HTTPS. Espera dos respuestas consecutivas válidas con una sola fila. Máximo seis GET de hasta cuatro segundos, espera de cinco segundos tras 404/503, y uno para confirmar, presupuesto total de 50 segundos y límite del paso de un minuto. La aplicación requiere dos lecturas consecutivas de 012 en `studiamatch_esquema_certificacion`. El marcador de transporte 008 permanece separado. Solo 011 puede aparecer mientras se espera la primera lectura de 012. Otra versión, retroceso, destino incorrecto, respuesta incompleta o fallo definitivo detienen la entrega. El GET prueba únicamente la versión visible. El control de historial completo sigue siendo independiente. Ver [migraciones](migraciones.md).

## Conexión de certificación

La web y Admin fijan el proyecto de certificación `qulwlgpjoqkkwzinqsjh`. Las variables anteriores `CERT_FREE_*` pueden coexistir durante el cambio, pero no sustituyen a las nuevas. No configurar el navegador con claves, orígenes de Supabase, mocks o servicios locales.

| Canal | Variables y control |
|---|---|
| GitHub Actions | `CERT_NUEVA_URL` y `CERT_NUEVA_PUBLICABLE`. El paso de versión requiere 012. El trabajo de evidencia, sin checkout ni permisos, lee las columnas completas 28/3/2. Se prueba en CI que pide las mismas columnas que el lector de Pages y rechaza relaciones rotas. Un vacío exige HTTP 200, arreglo vacío y `*/0` en cada respuesta vacía. |
| Pages, compilación | Las dos anteriores, `CERT_NUEVA_KEY_SHA256`, `CERT_NUEVA_PERMISO`, `CERT_NUEVA_PERMISO_SHA256` y `CERT_NUEVA_VERSION`. URL HTTPS sin barra final. Las huellas fijas de origen y publicable se cotejan con las de `web/scripts/version-certificacion.mjs`. Mantener `CERTIFICACION_MODO=free` y `CERT_PERIMETRO=verificado`. |
| Pages, servicio | Se verifican perímetro, modo, versión y huella del permiso con el manifiesto del export. Sin identidad vigente se deniega el recurso. El navegador usa exclusivamente el catálogo estático seleccionado. |
| Admin | Seguir [acceso directo](../admin/cloudflare/README.md). Las vinculaciones de servidor no se copian desde el proyecto anterior. |

El permiso editorial debe ser independiente, UTF-8 exacto, con origin de la nueva Free, version entera positiva y plazos since y until UTC en segundos. Durante este cambio usar `approved: []`. Su versión decimal no es la versión de migración. La clave pública de lectura no proporciona autorización editorial.

Para un permiso positivo en certificación, proporcionar el corte privado de 007 por `CERT_NUEVA_CORTE` y su referencia independiente `CERT_NUEVA_CORTE_SHA256`. Se comprueba la proyección exacta contra el permiso y se exige el origen anónimo 0/0/0. El servicio vinculado revalida la decisión antes de servir recursos. Si falta el canal se cierra el export positivo. El permiso vacío sigue sin necesitarlo.

- La autorización independiente identifica id de curso, edition como cadena decimal, revision positiva, start, zone, url, route, is_mock_data falso y sha256 de la proyección pública ordenada de curso, institución y categoría. H2 mantiene 28 campos. Los dos contadores y ROI van a null en esa proyección.
- `initial` fija round y capture UUID, rawHash de la captura FG2 y http 200. `decision` fija approval UUID, la misma round, digest de la revisión exacta y publication igual a approved. En ambos, at y until son enteros de microsegundos Unix UTC. La vigencia se redondea hacia abajo a milisegundos al servir. Las tres huellas de captura, revisión y proyección no son intercambiables.
- Solo la consulta privada determina si existe vigilancia. Debe devolver la decisión actual según `agreed` y `evidence_current`, la proyección de su revisión y monitor nulo explícito antes de la primera vigilancia. Tras una observación se exige el último 200 vigente de la misma fuente y URL, ronda posterior distinta, misma edición, fecha, revisión y digest. Si corresponde a otra edición, se detiene el export. No se acepta un permiso basado solo en FG3. Un cambio de corte interrumpe la compilación. La lectura de contacto bajo bloqueo y el vencimiento del Worker siguen siendo obligatorios.
- Los plazos estáticos no sustituyen la revalidación en PG. Una retirada posterior a la última comprobación requiere retirar o recompilar la salida ya servida. No hay garantía de invalidación instantánea del HTML.

Desde la raíz se conserva `sh web/scripts/pages-certificacion.sh`. El constructor comprueba CI y el árbol, confirma 012 dos veces antes de leer 28/3/2 y vuelve a verificar catálogo, versión, CI y árbol antes de entregar. Cada ronda del recibo admite hasta seis GET y 50 segundos. En condiciones normales son cuatro GET de versión y seis de catálogo. El recibo acredita esquema, no la carga de las 28 parejas privadas.

## Verificar sin aplicar

`inspectHistory(paths, read, trustedProject, observation)` en `db/free-nueva.mjs` toma rutas del árbol, lector de bytes, huella de proyecto fijada por separado y observación de lectura completa. El observador debe acreditar el destino por otro canal y recoger en el mismo corte el total, la secuencia ordenada de versión, nombre, cardinalidad y SHA-256 de la sentencia única, las tablas privadas, RLS forzada, acceso efectivo de los seis roles, RPC y contratos de vistas. Ver `snapshot` en `tests/pg17/free-nueva.mjs` para el formato PG17. En el ensayo la identidad es la huella de un clúster efímero.

Una base limpia da `initial`. Los prefijos ordenados de una a cinco versiones dan `partial`. Las seis dan `exact` sin pendientes. Una discrepancia detiene el control. Ningún resultado autoriza escrituras. El banco usa una sentencia por versión. Antes de dar por exacto un corte externo hay que comprobar también cómo registró sus bytes el escritor.

Para 005, 006, 007, 008, 009, 010, 011 y 012 se contrasta además `layout.inventory` con una referencia independiente. `inventorySQL` de `db/free-nueva/perfiles.mjs` calcula el SHA-256 de los objetos de `public` y ambos esquemas privados, definiciones, restricciones, disparadores, RLS, ACL, vinculaciones y accesos relevantes. Las consultas se ensayan con `search_path=pg_catalog` en PG17. La carga y la conciliación exigen el inventario de 006 y el mismo historial exacto. Una extensión, objeto adicional o diferencia de plataforma puede cerrar el control. Revisar la discrepancia sin actualizar la referencia desde el destino.

## Reproducir

En una copia de Linux con las dependencias fijadas de web ya instaladas, como usuario ordinario con Node 20.20.2 y PG17 en /usr/lib/postgresql/17/bin con pgcrypto, desde la raíz, ejecutar en aislamiento sin red.

```sh
node --test tests/catalogo/migraciones.test.mjs
bash tests/pg17/compile-queue.sh tests/compiled
bash tests/pg17/run.sh
```

El último comando incluye el ensayo nuevo. Para repetir solo esa parte usar `bash tests/pg17/free-nueva.sh`. Crea un clúster privado sin TCP y lo retira al terminar. Solo la prueba registra localmente cada sentencia en su transacción. `tests/pg17/flujo.sql` se ejecuta después de cargar 28 parejas sintéticas. Primero verifica las dos restricciones de inactividad originales de 005. Solo en su transacción desechable las sustituye por restricciones limitadas a un único par de ensayo. Revierte en conjunto esa excepción, los accesos de prueba, las políticas y las filas. El verificador compara el inventario completo y las filas originales tras ROLLBACK. Desplaza las fechas de los eventos sin cambiar el reloj del servidor. No instala funciones de simulación en el producto.

Para 004 se comprueba en Git el archivo de 3840 bytes. Solo en el historial se permite también la sentencia nativa acreditada de 3838 bytes con SHA-256 `c4143a8046dae23a5eda134ff438b3de0458dfc5ed30ca747670700121444c55`. Al añadir únicamente punto y coma y LF debe reproducir el archivo. En 005, 006, 007, 008, 009, 010, 011 y 012 se fija también la huella de cada sentencia derivada exactamente del archivo sin esos dos bytes, probada en PG17 local. No se presupone la forma del registro remoto. Otra representación, incluso un espacio adicional, detiene el proceso.

## Lote institucional privado de una sola entrada tras 006

La integración nativa solo instala el esquema y cambia el recibo de versión. La carga privada es posterior e independiente. `db/free-nueva/perfiles.mjs` no tiene red ni ejecutor, no se invoca desde Actions y no instala funciones. La única pareja de tablas para esta carga es `catalogo_privado.institutions` y `catalogo_privado.institution_profiles`. Siguen cerradas para la API.

### Forma del corte

Objeto con exactamente dos listas `institutions` y `profiles`, ambas de 28 objetos ordenados por el mismo UUID ascendente. Cada institución aporta cuatro claves y corresponde a un perfil con 25. El importador rechaza el formato anterior. Conservar transform y confidence anidados en reglas de selectores y etiquetas. La reducción solo corresponde a perfiles cuyo umbral original coincide con el valor predeterminado de cinco errores del Harvester de referencia. Detener un corte distinto y revisar su contrato antes de proyectarlo. No deducir país ni zona. Rechazar el slug `h3req1-test-fixture-20261026`. Proyectar las columnas por nombre desde una sola lectura coherente del productor. Todas las claves son obligatorias, incluso si el valor es null. Usar el texto exacto `jsonb::text` de PG17 en UTF-8 sin salto final. Fijar su `encode(sha256(convert_to(corte::text,'UTF8')),'hex')` por vía independiente. Evitar recodificar con JSON.stringify, que puede cambiar espacios y decimales.

| Grupo | Campos y condiciones |
|---|---|
| Institución | id UUID, name, slug y website_url de texto. Conservar el tipo text de name en 001 para valores varchar. |
| Identidad del perfil | institution_id UUID, site_type y discovery_mode de texto. |
| Enteros int4 | catalog_max_pages, catalog_scroll_iterations, detail_wait_ms y max_courses_per_run. |
| Texto o null | catalog_link_selector, price_regex y duration_regex. |
| Semillas | seed_urls es un arreglo JSON. 19 perfiles con semillas y 9 con arreglo vacío. El constructor comprueba enlaces HTTP o HTTPS sin credenciales en website_url y en las semillas. |
| Otros arreglos JSON o null | catalog_url_patterns, popup_close_selectors, title_prefix_removals, title_split_separators, allowed_url_patterns, noise_patterns y url_type_rules. |
| Objetos JSON o null | section_keywords, field_defaults, section_mode_map, section_course_type_map, field_selectors y label_selectors. |
| Arreglo, objeto o null | exclusion_patterns. |

En el primer nivel de field_selectors la clave description debe contener texto si aparece. Lo mismo rige para description_label de label_selectors. Los valores se revisan también recursivamente. El filtro no ejecuta los selectores.

No incluir estados heredados, contactos, notas, secretos, código, opciones de evasión, staging ni otras tablas. Revisar de forma independiente las claves anidadas y los valores libres antes de fijar el corte. Los rechazos preventivos del constructor no certifican por sí solos la ausencia de datos sensibles. No se ejecutan los patrones ni se consultan las URL. La base añade `is_active=false` a cada fila, fuera de la proyección importada. El lote no habilita descubrimiento, extracción, publicación ni operaciones editoriales.

### Envío y conciliación tras autorización separada

1. Acreditar proyecto, versión 006, 24 tablas protegidas, historial y permisos. Confirmar contexto directo postgres sin suplantación, facultades de 001, lectura privada, ventana sin otros escritores y respaldo. La identidad por esquema no distingue dos clones idénticos. Verificar el destino del conector por otro canal.
2. En memoria privada generar la sentencia única con `privateSQL(raw,pin)`. Verificar capacidad y custodia del canal, incluidas las trazas, antes de usar el campo SQL del conector de certificación. Base64 es reversible. No copiar el contenido a Git, chat, argumentos, ficheros, CI ni registros. Si no hay canal privado suficiente, detenerse sin dividir el lote.
3. El DO coteja el JSON canónico, huella y entorno, toma bloqueos y usa temporalmente el rol propietario con políticas limitadas a INSERT de filas inactivas. Primero instituciones, después perfiles. Retira esas políticas y la delegación antes de confirmar. Relee todo y contrasta la huella reconstruida. Si hay datos solo permite coincidencia exacta sin volver a insertar. Un error revierte la sentencia completa.
4. En otra conexión de lectura ejecutar exclusivamente el SELECT generado por `receiptSQL(pin)`. Exigir verified verdadero, misma huella independiente, instituciones, perfiles y pares iguales a 28, reparto 19 y 9, cero cursos y categorías, tres vistas vacías, ningún acceso nuevo. Ante acuse incierto conciliar por lectura y detenerse sin repetir la escritura. El recibo público de 006 acredita únicamente el marcador de versión.

El comprobante privado verifica los dos directorios, su huella, inactividad, historial, esquema, cero cursos y categorías y las tres vistas vacías. No certifica el resto de filas, la autorización del proyecto ni ninguna decisión editorial. Comprobar aparte las 24 tablas vacías antes de importar y, después, los 28 pares y el recuento cero de cada una de las otras 22 tablas en la ventana acordada. Una divergencia exige detener el proceso y revisar sin modificar el historial. El banco incluye una fila ajena al lote que conserva el recibo y muestra por qué es necesario el control separado.

## Propuesta histórica inactiva

La propuesta de 003 en `db/free-nueva/propuesta/` se conserva como antecedente sellado de #30. Su ensayo de regresión usa otra base sintética detenida en 002. No es parte de 005, 006 ni de la entrada privada. No cargar cursos, categorías, ediciones, usuarios o historial.

## Detención y retorno

Ante un fallo, conservar la entrega servida y cotejar el historial y la vista por lectura. No reenviar DDL ni reescribir el historial. Antes de integrar se puede retirar el parche completo. Si la versión ya fue aplicada, conservar su archivo en el historial y someter cualquier retirada de la vista a una migración compensatoria separada y autorizada. El paso de lectura no cambia el tráfico ni confirma la publicación de un sitio.
