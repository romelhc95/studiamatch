# Paquetes privados de certificación tras 007

Usar junto con [operación y retorno](operacion-007.md) y el [contrato de Admin](../admin/cloudflare/README.md). La preparación no habilita cuentas, origen, firma, cuota, trabajos ni correo. Mantener las rutas públicas existentes. Los servicios auxiliares son módulos RPC privados de Workers, sin ruta, cron, listener HTTP ni workers.dev. No entregar un binding de servicio al navegador. Desactivar el registro de entradas, cabeceras, valores, SQL y errores remotos.

## Compilación y montaje

En una copia de empaquetado, con Node 22, dependencias bloqueadas de web y de scripts/certificacion/services (incluidos los opcionales pg-cloudflare y esbuild de la plataforma) y la misma compilación Next aprobada que sirve la portada, conservar .next, out y las fuentes de ese build. Ejecutar en la raíz, usando como primer argumento del compilador el directorio real del build, incluso cuando se haya creado en un workspace temporal.

```bash
export NODE_PATH="$PWD/web/node_modules"
STUDIAMATCH_BUILD_TARGET=certificacion node admin/cloudflare/compilar-previa.cjs web admin/cloudflare
node scripts/certificacion/services/build.mjs ../paquetes-privados
```

Usar directorios de salida nuevos. Si la compilación vacía limpia su workspace, empaquetar antes de limpiarlo o repetirla en aislamiento y cotejar los CSS del manifiesto y las tres fuentes. Mantener los módulos fuera de Pages. El panel incluye la maqueta React y el CSS compilado con fuentes locales. Renderizar en la misma modalidad estática o por ediciones que la web.

## Compatibilidad por servicio

Conservar intacto el descriptor de la v12 cerrada, con `compatibility_date = "2026-10-19"` y solo `fetch_redirect_error`. Para homologar los paquetes nuevos preparar descriptores separados con esa misma fecha en cada servicio. Preservar el namespace de `AdminSession`, sus cuotas y sus enlaces. Declarar `nodejs_compat` explícitamente en los paquetes nuevos por el uso de `node:module`. Los cinco clientes PostgreSQL requieren soporte de sockets y el archivo ESM `pg.mjs` junto a su entrada, dentro del mismo paquete.

| Servicio | Entrada | Banderas del paquete nuevo | Hermano `pg.mjs` |
|---|---|---|---|
| Admin | `admin.mjs` | `nodejs_compat`, `fetch_redirect_error` | No |
| Enrol | `enrol.mjs` | `nodejs_compat`, `fetch_redirect_error` | Sí |
| Flow | `flow.mjs` | `nodejs_compat`, `fetch_redirect_error` | Sí |
| Panel | `panel.mjs` | `nodejs_compat` | Sí |
| Approve | `approve.mjs` | `nodejs_compat` | Sí |
| Site | `site.mjs` | `nodejs_compat` | Sí |
| Custody | `custody.mjs` | `nodejs_compat` | No |

En la prueba local con workerd del 2026-12-23 y fecha de compatibilidad 2026-10-19, la cuota de Admin admitió el 200 con `fetch_redirect_error` y rechazó 301, 302, 303, 307 y 308 sin seguir ningún salto. Sin esa bandera, incluso con `nodejs_compat`, el constructor rechazó `redirect: 'error'` antes de consultar la cuota. Mantener esa protección también en las llamadas a Auth de Enrol y al origen de Flow.

## Comprobaciones antes de activar

Tras el control de migraciones, `catalogo-ci` ejecuta [las pruebas del cliente PG simulado](../tests/catalogo/servicios.test.mjs) y [la comprobación de paquetes](../tests/catalogo/paquetes.mjs) sin red. Reutiliza los estilos compilados del catálogo de prueba, compila la vista previa y los servicios, exige los ocho archivos previstos y ejecuta `node --check` sobre cada uno.

La compilación y la carga local no acreditan el TLS efectivo del destino. Antes de activar, comprobar desde el runtime previsto la cadena de confianza, el nombre del servidor y la conexión de cada cliente al proyecto fijado. Exigir una transacción de comprobación con `COMMIT` confirmado. En un ensayo aislado con nombre discordante, exigir rechazo TLS y cierre acotado de la espera del cliente. Si falla la preparación del panel o del alta, verificar que se devuelve 503 antes de consumir la invitación. Mantener el servicio cerrado mientras falte evidencia. Confirmar en destino los límites de tamaño comprimido, CPU, subsolicitudes y conexiones, sin contratar ampliaciones automáticas.

## Cinco enlaces privados de Hyperdrive

Preparar cinco configuraciones distintas, una por Worker de certificación. Usar la [conexión directa de Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres) como [origen de Hyperdrive](https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-database-providers/supabase/) con el host `db.<project>.supabase.co` construido desde `certificationTarget.project`, puerto 5432 y base `postgres`. Excluir otros proyectos, poolers y la conexión directa del Worker. El custodio entrega cada contraseña únicamente al origen correspondiente de Hyperdrive mediante su canal privado. No usar contraseñas de origen, DSN, perfiles locales ni sustituciones de conexión en el Worker o en CI.

| CERT_SERVICE | Binding exclusivo | Usuario de origen |
|---|---|---|
| enrol | CERT_HYPERDRIVE_ENROL | sm_cert_enrol_client |
| panel | CERT_HYPERDRIVE_PANEL | sm_cert_panel_client |
| approve | CERT_HYPERDRIVE_APPROVE | sm_cert_approve_client |
| flow | CERT_HYPERDRIVE_FLOW | sm_cert_flow_client |
| site | CERT_HYPERDRIVE_SITE | sm_cert_site_client |

1. Cotejar independientemente historial, inventario y grupos de 007. Cada login NOINHERIT solo puede hacer SET de su grupo, otorgado por postgres sin herencia ni delegación. Conservar el vínculo ADMIN automático del creador ordinario de PG17 sin INHERIT ni SET. No retirar este vínculo para eludir la comprobación. Los roles carecen de acceso directo a las tablas privadas.
2. Verificar en la lectura de cada configuración [TLS verify-full con la CA del origen](https://developers.cloudflare.com/hyperdrive/configuration/tls-ssl-certificates-for-hyperdrive/), caché deshabilitada y [límite de conexiones](https://developers.cloudflare.com/hyperdrive/concepts/connection-pooling/) 5 por servicio. Es un límite flexible. Comprobar capacidad de la base, disponibilidad en el plan y coste incremental cero antes de continuar. Si no se acreditan, detener.
3. Contrastar por canal independiente los cinco descriptores y orígenes con `verifyDeployment(rows)` de [hyperdrive.mjs](../scripts/certificacion/services/hyperdrive.mjs). Cada elemento contiene `service`, `binding`, `bindingId` del descriptor y `origin` de la lectura independiente. Este último es una proyección sin secretos con exactamente nueve campos. Usar `id` de configuración, `host`, `port` numérico, `database`, `user`, `sslmode` igual a `verify-full`, `caId` del certificado comprobado, `cacheDisabled` booleano verdadero y `maxSize` numérico 5. Cada configuración exige un `id` distinto de 32 caracteres hexadecimales en minúscula sin guiones e idéntico a su `bindingId`. Los cinco orígenes deben compartir el mismo `caId`, UUID de 36 caracteres hexadecimales en minúscula con los guiones del formato 8-4-4-4-12 incluidos. Conservar ambos formatos tal como se recibieron. El custodio debe comprobar por separado la huella SHA-256 del DER de la raíz de certificación, su estado activo y su asociación exclusiva a Hyperdrive. La igualdad de referencias en el montaje no acredita esos hechos. No completar campos ausentes con valores previstos. Rechazar ID repetidos, enlaces cruzados y descriptores adicionales.
4. Entregar únicamente el objeto `origin` propio como binding JSON `CERT_DB_POLICY` de cada servicio, además de su binding Hyperdrive, `CERT_SERVICE`, `CERT_VERSION` (20261228144341) y `CERT_DB_WITNESS`. Este testigo es el SHA-256 hexadecimal de cuatro textos UTF-8 unidos por | en orden, studiamatch-cert-v2, cluster_name, nombre de la base y OID decimal de admin_privado.signing_keys. Fijarlo independientemente. Eliminar `CERT_DB_PASSWORD`. El Worker rechaza configuraciones contradictorias.
5. En los cinco entrypoints por defecto llamar por RPC privada a `databaseReady()` sin argumentos. Exigir la versión exacta en los cinco. La sonda abre una transacción de solo lectura y verifica el login, la base y TLS en el origen antes de SET LOCAL ROLE. Después valida PG17, grupo, privilegios, testigo, marcador y COMMIT. No consume invitaciones, ejecuta órdenes ni emite correo. Conservar además `ready()` en Enrol y Panel como requisitos de alta, incluidos los controles de Auth.
6. Ante cualquier deriva o cierre incierto, detener y conciliar. Para retirar, separar los enlaces y la configuración de cada origen, bloquear el login, retirar su grupo y comprobar el cierre de las sesiones del pool por el canal del custodio. Conservar el vínculo administrativo hasta eliminar el cliente y verificar por lectura nueva. No pasar al cliente directo anterior con estos logins.

El [cliente pg](https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-drivers-and-libraries/node-postgres/) usa los componentes virtuales del binding por operación. El nombre virtual de [workerd](https://github.com/cloudflare/workerd/blob/main/src/workerd/api/hyperdrive.c%2B%2B) queda restringido a 32 dígitos hexadecimales y el sufijo `.hyperdrive.local`. Una representación diferente requiere volver a homologar el montaje. Hyperdrive gestiona el tramo TLS al origen. El indicador de cifrado en PostgreSQL no demuestra por sí solo la validación de la CA o del nombre. El binding tampoco atestigua el ID, el uso de caché o los límites. Repetir el cotejo de montaje al cambiar configuraciones.

## Separación obligatoria

| Módulo y ámbito | Consumidor y contrato |
|---|---|
| enrol.mjs · enrol | CERT_ENROL de Admin. ready, deadline, send y complete. CERT_AUTH_PUBLICABLE bajo el pin del proyecto, CERT_AUTH_INVITE_KEY solo en el emisor aislado, CERT_AUTH_POLICY y CERT_AUTH_POLICY_SHA256 externos según el contrato del plazo de Auth. Solo invita y comprueba usuario en el Auth fijado. La credencial del emisor puede tener privilegios adicionales en origen y requiere custodia y aprobación específicas. |
| panel.mjs · panel | CERT_PANEL de Admin. ready, command sobre el cuerpo firmado y render de los campos de ficha con marcador aislado. Sin token de sesión en el SSR. |
| site.mjs · site | INFORMATION de Pages. CERT_MODE editions para el entrypoint por defecto o static para StaticSite, nunca intercambiarlos. CERT_PERMIT y CERT_PERMIT_SHA256 del permiso independiente correspondiente. El modo por ediciones exige el mismo pin CERT_NUEVA_EDICIONES_SHA256 en Pages. No expone el corte privado. |
| approve.mjs · approve | El custodio independiente conserva Origin.approve. Solo el entrypoint por defecto con admit puede vincularse como CERT_APPROVER del ejecutor. |
| flow.mjs · flow | run desde un conductor privado autorizado. Solo manual y con aprobación por orden. Mantener pausado hasta homologación. |

En admin.mjs conservar los ajustes de firma, plazo, sesión, origen, cuota y clave publicable del Worker. Añadir CERT_PANEL_VERSION de 007, CERT_INVITE_TTL y los dos servicios. Si procede enlazar CERT_CUSTODY. El alta exige ambos ready antes de verificar la invitación y el acuse de complete tras MFA. El acuse corresponde al COMMIT de la membresía y la auditoría de 007. Ante cierre incierto conciliar antes de otra actuación. La recuperación con factor existente no consume una reserva. El custodio debe verificar el titular y ejecutar la reserva única por el contrato privado de 007 antes de invocar send. No se añade ruta de administración de Auth.

En site.mjs crear de forma separada el namespace SQLite InquiryQuota como CERT_CONTACT_QUOTA y custodiar CERT_QUOTA_KEY de 32 bytes hexadecimales. Un dueño transaccional permite tres solicitudes por minuto UTC por IP y por correo normalizado en este piloto. Conserva solo contadores por HMAC, descarta las ventanas anteriores en la siguiente consulta. Aprobar el umbral antes de habilitar. Los avisos siguen en el servidor de Pages según operación 007. Se exige registro previo y cada destinatario se reclama por separado. Sin configuración mantener la recepción cerrada.

## Una orden manual

Tras identificar y activar el único par mediante el contrato de doble aprobación de 007, fijar CERT_ORIGIN HTTPS sin ruta, CERT_INSTITUTION, CERT_PAIR y CERT_ORDER_SHA256 por separado en los dos servicios. El custodio verifica los bytes antes de fijar su propio pin. El ejecutor no puede elegirlo. No derivar aprobaciones del cuerpo recibido.

La entrada es la cadena JSON compacta exacta con kind, since y until en milisegundos Unix, order según operación 007 y únicamente los identificadores de extracción o comprobación necesarios. Máximo cinco minutos. Para kind run omitir scheduled. FG1 recibe la semilla exacta. Antes de FG2, usar kind origin con el objeto de approve_origin, incluido el segundo actor y su vencimiento. FG2 añade rule según courseReader y usa la URL de la candidatura aprobada. FG3 añade grant de la edición aprobada para monitorFor y exige en order la decisión y massFailure booleano ya cotejado. La autorización se renueva para cada orden. No repetir el mismo job. Un acuse incierto exige lectura independiente.

El único GET de origen consume datos estructurados, sin credenciales, parámetros ni redirección. Aprobar por fuera las exclusiones del perfil, la URL, DNS y el egreso público en cada ventana. El código no realiza resolución DNS independiente ni rastreo general. La admisión y el recibo se validan por 007. No habilitar lectores ni horarios sin esos controles.

custody.mjs separa el entrypoint de sellado para CERT_CUSTODY del entrypoint Engine para CERT_ENGINE del flujo. Requiere CERT_MASTER de 32 bytes hexadecimales, CERT_PROVIDER y CERT_MODEL autorizados. Si se configuró motor, Engine necesita CERT_EXTRACTOR.extract como adaptador privado del proveedor homologado. Este adaptador recibe el material solo en memoria, debe acotar la salida y excluir registros. No se incluye un proveedor externo. Sin motor configurado se mantiene la extracción estructurada local.

## Retorno

Pausar y conciliar órdenes y avisos pendientes. Desactivar el par con su decisión independiente. Revocar la vigencia del permiso público y volver al catálogo cerrado verificado. Retirar bindings, versión y accesos del piloto tras cerrar los flujos pendientes. Mantener la protección de acceso y la historia de 007. No ejecutar SQL de reversión de instalación. Retirar el parche de código solo en copia limpia. La versión anterior permitía consumir invitaciones sin panel, por lo que no se debe restaurar el alta anterior en servicio.
