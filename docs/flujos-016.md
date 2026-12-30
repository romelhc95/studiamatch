# Servicio de catálogo y entrega por cambios

La instalación 016 de certificación deja vacías las fuentes y las capturas del servicio. Ninguna migración previa cambia. Las órdenes históricas se conservan para consulta y regresión. La vía de servicio cierra si encuentra un plan u orden del piloto. Desvincular los lanzadores antiguos antes de montar el servicio.

## Iniciar y revisar

En **Actions → Flujos de catálogo**, elegir develop o main y ejecutar. GitHub debe conocer el archivo en la rama predeterminada. El trabajo valida rama protegida, revisión vigente y primer intento. Ejecuta FG1, FG2 y FG3 en orden con un resumen por paso. Solo acepta inicio manual. No se usa una etiqueta.

En **Administración → Horarios**, elegir **Ejecutar ahora** en la tarjeta de una estación. Requiere sesión vigente, MFA, rol Admin, cuota y una vista vigente de un uso. El aviso confirma la solicitud, no la captura. El despertador recoge la solicitud en su siguiente minuto. Caduca en cinco minutos. Actualizar para consultar las últimas diez ejecuciones de cada estación. Cada una muestra la hora de Lima, motivos de inicio, estado, duración y detalle de capturas. Una ejecución sin fuentes elegibles figura como **Sin capturas** y sustituye el resultado anterior. Un error HTTP conserva su código. La duración de una ejecución abierta corresponde al tiempo transcurrido hasta la consulta.

**Editar** permite elegir días, hora y pausa con motivo. Solo FG1 ofrece el último domingo. El inicio manual conserva la fecha de calendario y funciona con el horario apagado. La autorización de fuente, los límites y el permiso público siguen siendo obligatorios. No confundir la pausa de horario con la retirada de la fuente.

| Ambiente | Calendario inicial de Lima | Disparo manual |
|---|---|---|
| develop | Sin programar en una base limpia. Se respetan horarios explícitos guardados | Actions y Admin |
| main | FG1 el último domingo del mes a las 00:00, FG2 a diario a las 00:00, FG3 a diario a las 06:00 | Actions y Admin |

Montar **un solo** dispatch por ambiente con evento programado cada minuto (`* * * * *`). No añadir otro reloj a GitHub. El sondeo reclama las estaciones coincidentes antes del trabajo y procesa FG1 antes de FG2. Un corte no autoriza repetir el evento. La fecha de reserva de calendario impide consumir dos veces la misma ventana. Las señales perdidas no se recuperan retroactivamente. Cada captura se identifica por ejecución, estación y paso. Hay exclusión de capturas simultáneas por origen. Los inicios independientes siguen sujetos al intervalo y cuota, no constituyen una exclusión diaria del inicio manual.

## Coincidencias y conciliación

La tabla privada routine_execution registra una ejecución por estación desde la reserva. routine_run guarda las capturas relacionadas. Hay un índice único para la ejecución abierta de cada estación y otro para cada origen en vuelo. Si coinciden en el mismo minuto el botón de Admin, la ventana prevista y una señal de Actions, se conserva una ejecución con los tres motivos. Se registra la fecha de la ventana solo cuando efectivamente corresponde. El disparo que se suma queda sin trabajo propio. En Actions esto puede verse como idle. La comprobación definitiva es el historial del portal.

Una captura abierta durante al menos 30 segundos sin resultado, o una ejecución abierta durante 45 minutos, exige conciliación. No reenviar la señal ni el GET. El custodio debe cotejar el ambiente, estación, identificador de ejecución, trabajos pendientes y registros independientes. Si no hay certeza sobre el efecto de la captura, conservar la incertidumbre. Para cerrar de modo conservador, el custodio de instalación bajo postgres y rol temporal sm_catalog_owner puede invocar la función privada routine_reconcile con estación, ejecución exacta y huella única de 32 bytes de la constancia. Verificar esos datos antes de la llamada y retirar la pertenencia temporal en la misma transacción. La función confía en el custodio para acreditar la constancia, rechaza cierre anticipado o repetido y nunca acepta resultados de negocio. Mantiene la fecha de la primera ausencia y no inventa un estado HTTP. Una ejecución conciliada no se reutiliza. Esta operación no está disponible en el portal ni en la RPC del emisor.

## Registro y calidad

El custodio controla routine_source bajo el propietario temporal de catálogo. Registrar solo directorios y perfiles acreditados con semilla, origen, huella del par, reglas de URL, límite diario, separación y vigencia. Una edición de política incrementa su revisión. La inserción deja el origen deshabilitado por defecto. No se activa el perfil del piloto. Consultar el formato en tests/pg17/routine.mjs sin trasladar los datos de ensayo.

* FG1 registra instituciones candidatas desde directorios JSON-LD autorizados. El descubrimiento no concede acceso a nuevos dominios.
* FG2 elige una institución por ejecución según antigüedad, sigue solo enlaces autorizados del perfil o una entrada directa y valida los pilares de 011, identidad y fecha. No usa motores externos. Una incidencia entra en la cola editorial con su enlace. Es una revisión de evidencia, sin inventar una edición editable. Corregir la fuente o regla acreditada y capturar de nuevo.
* FG3 comprueba las fichas calificadas. Prioriza las URL sin vigilancia anterior y después la de vigilancia más antigua, incluso si pertenecen al mismo origen y comparten cuota. Fecha diferente o evidencia inconsistente impide la lectura. Un 404/410 inicia la gracia y otro posterior a 72 horas permite baja terminal. Un 503 no la cancela. Un cambio de fecha requiere nueva captura válida y monitor posterior.

Site de certificación exige permiso del origen con publish_until vigente, modalidad y demás datos completos, inicio vigente, captura de menos de siete días y monitor 200 posterior concordante de menos de 24 horas. Usar el modo CERT_NUEVA_PILOTO 016 con corte service-016 independiente. Contacto cerrado. Calcular la capacidad antes de activar. Con más de siete instituciones y una rotación diaria algunas evidencias caducarán. Un retraso de FG3 también puede dejar un intervalo sin visibilidad.

## Aislamiento y despliegue

Compilar con scripts/certificacion/acciones/build.mjs y las dependencias fijadas de los dos paquetes. Los módulos pulso y pasarela se conservan solo por compatibilidad de pruebas históricas.

1. Fijar BRANCH y COMMIT por pasarela routine-gateway. Los hosts de trigger.mjs son referencias de montaje. La audiencia de Actions incluye rama, estación y paso. El receptor coteja el HEAD protegido. No se admiten secretos de publicación en Actions.
2. Vincular PUBLIC_SOURCE a public-source sin ruta pública y restringir PUBLIC_ORIGINS y PERMITTED_URLS mediante listas JSON independientes. El montaje de salida debe excluir DNS privados y destinos internos. Se rechazan redirecciones y no se reenvían cabeceras del solicitante.
3. En certificación configurar el ámbito HTTPS routine del contrato 008 con clave independiente. Revisar con Seguridad la superficie sm_routine accesible a anon solo con firma y control de repetición. El panel mantiene su propia identidad y firma. No dar permisos de tabla al navegador.
4. En main vincular PRODUCTION a Production y ADMIN_PRO_FLOWS a ProductionSchedule del paquete production, en dos instancias distintas con PRO_SCOPE routine o panel, PRO_PUBLICABLE, PRO_HTTPS_KEY y PRO_WITNESS propios. Se rechaza mezcla con certificación. El servidor de Pro debe acreditar por separado los RPC sm_panel y sm_routine, incluido poll bajo bloqueo, valores iniciales defaults solo si no existe configuración, historial y revalidación de sesión. Esta migración de Free **no instala** esos contratos en Pro. El botón en Pro se limita al vínculo exclusivo de operaciones de horario.
5. Montar Release como se indica abajo. Es independiente del reloj de FG y no inicia capturas.

El repositorio aporta el receptor y los adaptadores, no las capacidades de publicación del titular. Ensayar con dobles antes de vincular. Quedan por validar recursos de red, cuotas, permisos y contratos en cada destino. Cada ejecución tiene un máximo de 100 pasos por estación. Una separación superior a 60 segundos detiene el conductor antes de seguir. Verificar también límites del runtime y carga del sondeo antes de activar.

Para retirar, detener el despertador y los dos ingresos manuales, conciliar reservas pendientes, deshabilitar orígenes y retirar vínculos y secretos propios. Conservar el historial. La inversa Git no desinstala SQL. Una base ya actualizada requiere una migración compensatoria revisada.

### Coincidencia entre estaciones

Si Actions se incorpora a una ejecución abierta, recibe `joined`. El cliente consulta exclusivamente el cierre de esa ejecución con `watch` y su propia audiencia OIDC. Hace hasta 30 consultas separadas por cinco segundos. Solo `closed` permite seguir. Una respuesta dudosa, una conciliación o el agotamiento del plazo detienen el avance y requieren revisar el historial antes de proceder. No se repite la captura.

El reloj reserva primero las ventanas y espera antes de tomar FG2. En la base, el mismo bloqueo serializa el cotejo de FG1 y la toma de FG2. La ventana registrada se conserva aunque falle la espera. El adaptador de producción debe admitir también `watch` con la misma semántica y aislamiento de ejecuciones.

### Release después del merge

En develop hay dos actividades independientes para el mismo SHA protegido. Catálogo conserva sus dos trabajos obligatorios y verifica la aplicación nativa de Free. Artefacto de certificación genera y deposita seis módulos. Solo Release publica Workers. Git de Pages sigue siendo el único publicador web. Las entregas del plano de control (Release, sus cuatro entregadores y el pin del workflow) se administran fuera de los seis módulos.

**Constructor y depósito**

* entrega-cert.yml solo escucha push en develop protegido del repositorio fijado. El primer trabajo usa Ubuntu 24.04, Node 20.20.2, acciones fijadas, checkout sin persistir credenciales e instalación por lock sin scripts. El constructor de datos de ensayo compila los estilos y las entradas en un espacio sin red y entorno vacío. El artefacto contiene exclusivamente bytes de módulos, huellas, ejecución, SHA, árbol y primer padre. Considerarlo público. Nunca incluir configuración privada o secretos. Las pruebas y las descargas del código y dependencias son pasos distintos.
* El segundo trabajo usa otro runner, sin checkout. Solo necesita id-token write. Descarga el artefacto del mismo run sin ejecutar su contenido, verifica su digest y envía una vez el paquete con OIDC ligado a esos bytes. POST /package en release-cert.studiamatch.com acepta únicamente la identidad inmutable de este workflow y primer intento. Validar que la protección de la rama continúa vigente. Limitar el perímetro al método, tamaño y ruta previstos. /ready sigue siendo GET de lectura exclusiva.
* Release valida firma, repositorio, identidad, rama, HEAD, primer padre, árbol, workflow fijado independientemente, tamaño y bytes. Antes de reservar contrasta además la conclusión del productor y su único artefacto con nombre ligado al digest. Relee Catálogo, PR integrado, revisión independiente, HEAD y archivos. La procedencia depende de GitHub, el código aprobado y la integridad de sus runners. La huella del contenido JSON es distinta de la del ZIP de transporte.

**Montaje único antes del primer merge**

1. Cotejar una versión anterior recuperable al 100 % de cada Worker. Sus nombres son studiamatch-cert- con sufijos panel, site, public-source, routine-gateway y dispatch, además de studiamatch-admin-certificacion. Un módulo por Worker con el nombre del sufijo y extensión .mjs (admin.mjs para el último). Revisar en destino los enlaces, fechas, banderas, ámbitos, rutas, cuotas y secretos heredados. Fijar COMMIT de la pasarela igual al SHA inicial, incluso para una versión de retorno inerte. Sin versión anterior acreditada, detener.
2. Compilar el plano de control revisado. En INVENTARIO privado incluir account, workers (de cada nombre corto a ID de Worker distinto de 32 hexadecimales en minúsculas, sin guiones. Las versiones, retornos y despliegues exigen UUID de 36 caracteres con guiones) y policies (huellas de policyPin de cut-stage.mjs sobre cada versión verificada, con COMMIT normalizado solo para la pasarela). Generar en un directorio privado nuevo los cuatro descriptores. Mantener los entregadores RPC sin rutas HTTP ni cron. Solo Release debe poder invocarlos. Usar un diario SQLite propio y conservar su identidad.

```sh
node scripts/certificacion/acciones/build.mjs "$MODULOS"
node scripts/certificacion/acciones/delivery-prepare.mjs "$INVENTARIO" "$MODULOS" "$SALIDA"
PIPELINE_SHA256="$(sha256sum .github/workflows/entrega-cert.yml | cut -d' ' -f1)"
node scripts/certificacion/acciones/release-config.mjs develop "$INITIAL_HEAD" "$PIPELINE_SHA256" > "$MODULOS/wrangler.json"
```

3. DATABASE requiere CERT_AUTH_PUBLICABLE del proyecto fijado, RELEASE_WITNESS del destino 008 y RELEASE_KEY exclusiva de ámbito release. El custodio habilita por separado esa clave en https_keys con vigencia limitada. No reutilizar claves de servicio. La 016 pendiente incorpora public.sm_release, limitada a la operación ready firmada 008, sin usuario, con reto, vía autenticador y TLS, sin escribir nonces. La misma solicitud de lectura podría repetirse dentro de los 30 s de vigencia. El cliente exige su propio reto fresco. Solo devuelve nonce, versión e inventario estructural calculado. No acepta órdenes ni devuelve historial o filas. La marca y el inventario no demuestran todos los bytes del historial remoto. El historial se coteja aparte al instalar. No instalar encima de otra 016.
4. SERVICES, FLOWS y ADMIN requieren por grupo CF_STAGE_TOKEN para consultar identidad, versiones y repartos y crear versiones con deploy=false, y CF_DELIVERY_TOKEN para leer y cambiar únicamente el reparto autorizado. Separar credenciales y limitar a sus propios recursos. Los dos permisos coexisten en cada adaptador, no constituyen dos custodios independientes. Si el proveedor no permite ese alcance efectivo, mantener cerrado. No introducir permisos amplios, credenciales de PostgreSQL, tokens de despliegue o VPC en GitHub.
5. Validar externa e independientemente dominio, autenticación, acceso privado, disponibilidad de la API, límites y coste. Habilitar un solo cron de Release cada tres minutos en certificación. Sin paquete no reserva ni consulta GitHub. En main se conserva su cron de cinco minutos y sus propios vínculos de producción. No conectar Pro al depósito. El cron de entrega es independiente del calendario de FG.

**Por corte y ante fallos**

El diario registra los seis retornos antes de cargar. Exigir nodejs_compat y fetch_redirect_error en Release y los cuatro entregadores. Los seis Workers de retorno deben admitir fetch_redirect_error. Las alarmas del mismo objeto consumen una sola fase cada vez. Primero preparan por grupo las versiones al 0 % con secretos heredados por UUID. Solo cambian los módulos con bytes diferentes y siempre la pasarela para fijar COMMIT, incluso en cambios exclusivos de documentos o BD. Después los cuatro preflight verifican el perfil común y los retornos. La fase de promoción vuelve a validar el origen. Una alarma de cierre separada relee los cuatro grupos con el mismo perfil y comprueba otra vez la cabecera protegida antes de actualizar el diario. Una discrepancia o lectura incierta conserva la reserva y el paquete sin reenvío. Exigir gatewaySha igual al SHA integrado. Un 204 de Pages requiere el SHA y árbol correctos y relectura de los cuatro grupos, incluidos los que no cambiaron.

Con paquete y CI disponibles, hasta 180 s de sondeo y 135 s de admisión de fases dejan margen dentro de los 360 s de Pages. No es una garantía de latencia. Una fase ya iniciada puede tardar más. Si se retrasa la compilación o falla la verificación, Pages conserva su versión previa. Serializar merges. No reiniciar el diario ante pérdida de acuse, fallo parcial, desfase o interrupción. Pausar el cron y comprobar las alarmas pendientes. Contrastar staging, loading, returns, receipt-por-grupo, profile, checked, pending y ready con el inventario independiente de versiones y repartos. La ausencia de acuse no prueba ausencia de efecto. No completar por suposición ni repetir. Una recuperación manual requiere autorización separada por los retornos acreditados. La inversa Git no revierte tráfico ni BD. Retirar primero el consumidor Pages antes de deshabilitar la barrera.
