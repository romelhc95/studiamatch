# Admin · Acceso directo

El Worker cerrado `worker.mjs` devuelve 503 sin cookies ni redirecciones. `certification.mjs` mantiene la referencia del cierre inicial de certificación. Los dos módulos de acceso de la tabla fijan su destino al importarse. Una petición solo puede coincidir con el origen HTTPS de su módulo.

| Entorno | Origen | Módulo | Descriptor | Proyecto |
| --- | --- | --- | --- | --- |
| Certificación | `https://admin-certificacion.studiamatch.com` | `certification-free.mjs` | `certification-free-quota.metadata.json` | Free |
| Producción | `https://admin.studiamatch.com` | `production-pro.mjs` | `production-pro.metadata.json` | Pro |

El descriptor de certificación conserva su namespace existente. El de producción describe la creación inicial de su propio namespace SQLite en un Worker independiente. No reutilizar la migración inicial en actualizaciones. Cada contador privado debe estar vinculado exclusivamente al Worker previsto. Verificar el nombre y destino de cada binding por separado antes de habilitar. No incluir secretos en los descriptores.

## Configuración de servidor

| Control | Certificación | Producción |
| --- | --- | --- |
| Activación explícita con `true` | `ADMIN_CERTIFICATION_ENABLED` | `ADMIN_PRO_ENABLED` |
| Origen HTTPS exacto | `ADMIN_CERTIFICATION_ORIGIN` | `ADMIN_PRO_ORIGIN` |
| URL de Supabase sin barra final | `SUPABASE_FREE_URL` | `SUPABASE_PRO_URL` |
| Clave publicable y huella SHA-256 | `SUPABASE_FREE_PUBLISHABLE_KEY`, `SUPABASE_FREE_PUBLISHABLE_KEY_SHA256` | `SUPABASE_PRO_PUBLISHABLE_KEY`, `SUPABASE_PRO_PUBLISHABLE_KEY_SHA256` |
| Prefijo de materiales y vínculos | `ADMIN_` | `ADMIN_PRO_` |

Para cada prefijo se requieren `SESSIONS`, `QUOTA`, `RPC_SIGNING_KEY_ID`, `RPC_SIGNING_VALID_UNTIL`, `RPC_SIGNING_SECRET`, `SESSION_SECRET`, `QUOTA_SECRET` y `MATERIAL_SHA256`. El plazo es una fecha UTC finita. Los tres secretos son valores hexadecimales distintos de 64 caracteres. El custodio proporciona por separado la huella SHA-256 en hexadecimal de los bytes UTF-8 de `JSON.stringify([project, keyId, signing, session, quota])` para el proyecto previsto. No registrar los valores. La referencia y la huella de la clave publicable están fijadas en `targets.mjs`. La mezcla de entornos, ausencia, discordancia o caducidad bloquean el acceso.

El verificador de materiales comprueba la coherencia de cada conjunto. La independencia de la custodia y los vínculos efectivamente instalados requieren comprobación externa. Mantener la activación deshabilitada hasta acreditar el gateway firmado del proyecto, el contrato de rol activo, el dominio, los bindings y la cuota. Una política de acceso anterior al Worker puede impedir el ingreso directo.

## Cambio de proyecto de certificación

La entrada fija `https://qulwlgpjoqkkwzinqsjh.supabase.co` y la nueva huella publicable. Los nombres `SUPABASE_FREE_*` se mantienen en el descriptor, con valores del nuevo proyecto. No reutilizar el conjunto de v10. Antes de activar se requieren una firma vigente en el nuevo proyecto, secretos propios de sesión y cuota, la huella independiente de sus materiales y los dos vínculos privados verificados. Sin configuración válida continúa el cierre 503.

La selección del Durable Object y las claves de cuota de certificación incluyen el prefijo `cert:qulwlgpjoqkkwzinqsjh:`. Una cookie previa no selecciona al propietario anterior. Al cambiar de proyecto se exige un ingreso nuevo. La separación lógica no elimina estados previos ni revoca por sí sola sesiones de versiones antiguas.

002 exige un JWT autenticado del emisor del proyecto con AAL2. El Worker envía a `admin_signed_rpc` el nombre `admin_current_user_role`, argumentos vacíos, texto firmado `{}`, dos firmas y un nonce por lectura. Solo el resultado JSON escalar `"admin"` otorga acceso. La instalación de 005 no crea cuentas, factores, firmas ni membresías. Comprobar esos requisitos por separado.

## Acceso y cierre

GET /admin/login sirve directamente el formulario de correo y contraseña. La cuota por IP y cuenta precede a Auth. El siguiente formulario pide seis dígitos de la aplicación TOTP. El servidor verifica la cuota por sujeto, la identidad, el factor TOTP registrado, AAL2 y el rol `admin` mediante `admin_signed_rpc` en el mismo proyecto. La consulta firmada consume cuota `rpc-read` en cada verificación. Solo entonces se emite la sesión. La lectura del panel vuelve a verificar el rol, muestra identidad activa y permite cerrar la sesión. La interfaz de cuentas de prueba queda fuera del Worker.

Sin sesión, GET `/`, `/admin/login/`, `/admin` y `/admin/` devuelven 303 a `/admin/login` sin conservar parámetros ni abrir sesión. Una navegación pública de nivel superior sin credenciales puede llegar desde otro sitio. Las solicitudes privadas y POST conservan la comprobación de origen. El formulario de acceso responde 200 y nunca devuelve a la raíz. Si hay sesión, visitar el formulario no la cierra. Un nuevo POST de acceso desde ese formulario exige CSRF y cierre local del propietario anterior antes de abrir un flujo en otro objeto.

El formulario anónimo vence a los cinco minutos. En el mismo objeto, SQLite conserva únicamente la huella de la referencia y el vencimiento absoluto en la fila única de `login_form`. Si se pierde la instancia, la coincidencia de la cookie permite continuar únicamente ese primer paso, sin renovar su plazo. Tras validar origen, campos y CSRF, el servidor consume la fila en una transacción y confirma la persistencia antes de consultar cuota y Auth. Una alarma limpia la fila abandonada. Si el POST nativo llega sin referencia vigente (también sin JavaScript), se mantiene el 403 HTML con enlace manual a `/admin/login`, sin redirección ni reenvío. Una sesión previa, el cambio de cuenta y Authenticator no se recuperan desde esa fila. El formulario de cambio de cuenta vincula su plazo al CSRF.

En el acceso ordinario, el primer formulario anónimo incorpora un script fijo autorizado por huella CSP. Al continuar con datos válidos hace un GET de comprobación al mismo `/admin/login`, con la referencia CSRF en `X-SM-Login-Form`. El servidor reutiliza la referencia si le quedan más de 15 segundos. Con menos margen o sin cookie emite otra de 300 segundos en un propietario nuevo. La cookie auxiliar `__Host-sm-renew` se limita al inicio de sesión y nunca sustituye por sí misma las cookies de Authenticator o del panel. El servidor exige que el flujo original aún coincida o ya no esté presente. Una sesión u otro flujo bloquean la comprobación.

El script solo actualiza el campo CSRF antes de un único envío nativo. No lee correo ni contraseña. Si se interrumpe el GET, se oculta la pestaña durante la espera o se agotan los 10 segundos, los campos se conservan y se puede volver a pulsar Continuar o Enter cuando termine esa comprobación. Un nuevo intento manual descarta el aviso y exige otra comprobación. Una respuesta contradictoria o un retroceso del reloj bloquean el envío. Al iniciar el POST, el botón queda bloqueado incluso si se desconoce el resultado. No hay sondeo ni reintento automático.

En Authenticator, otro script fijo autorizado por huella anuncia la verificación y bloquea el doble envío sin leer el código. Sin JavaScript, el servidor consume el reto una sola vez. Un segundo POST HTML válido durante la verificación devuelve 403 con aviso y sin cookies.

Si se pierde la respuesta, volver a `/admin/login` con la referencia TOTP consumida permite comenzar de nuevo. Mientras se verifica se reconoce en memoria. Tras el éxito, `totp_return` conserva en el propietario solo la huella y el vencimiento original del flujo, incluso tras reinicio. Se descarta al comprobar su caducidad, al revocar o al vencer la sesión. La coincidencia solo permite devolver un primer formulario de otro propietario con CSRF nuevo y cookie auxiliar ligada al flujo anterior. Una sesión o reto posterior tienen prioridad. Con o sin JavaScript se deben enviar voluntariamente las credenciales y completar un reto nuevo. Sin JavaScript, si el formulario caduca hay que volver al inicio.

Tras TOTP, el servidor redirige a `/admin/` y revalida la sesión. Un 401 por reinicio o caducidad en la lectura HTML del panel caduca la cookie y redirige a `/admin/login`. La API conserva 401. Un flujo perdido en el propio formulario puede sustituirse una vez sin repetir el envío de credenciales. Un formulario rechazado con respuesta HTML conserva el estado y `Retry-After` cuando corresponde, caduca el flujo y ofrece volver al inicio. Los rechazos tardíos se descartan si el flujo cambió.

El cierre invalida primero la sesión local. El formulario vuelve a `/admin/login` mediante 303 y el cliente API mantiene 204. Un acuse remoto incierto no restituye la sesión. Las cookies son opacas, Secure, HttpOnly y SameSite Strict. La custodia del cliente Auth es efímera. Sin ella el objeto revoca y exige nuevo acceso.

## Estado privado local

`session.mjs` recibe una transacción inyectada. `sqliteSessions(storage)` usa `storage.sql.exec` y `storage.transactionSync` de un Durable Object con SQLite. Las instancias deben resolver la misma sesión al mismo almacenamiento. La fila contiene dos huellas, vencimiento fijo de 30 minutos y revisión. El identificador de usuario, el rol, la cookie original y los datos de Auth quedan fuera de SQLite.

Cada lectura requiere una nueva identidad verificada por el adaptador. Un reinicio sin proveedor de identidad válido deniega y revoca la sesión. Un resultado tardío se descarta si cambió la revisión o desapareció la fila. La salida elimina la fila antes de iniciar el cierre remoto. El servidor debe enviar de inmediato la respuesta local y tratar `settled` por separado. El cierre tardío solo informa del resultado remoto.

Las mutaciones requieren origen y CSRF. El almacenamiento por sí solo no recupera una sesión Auth.

## Comprobación

Desde la raíz, `node admin/cloudflare/worker.test.mjs` comprueba la página, las cabeceras, el aislamiento y el ciclo de sesión. Node 20 usa un almacén simulado y Node 22.24 permite repetir los casos con SQLite en memoria. `catalogo-ci` ejecuta también las pruebas del adaptador y la continuidad entre pestañas. Las pruebas de ambos destinos se ejecutan en el paso de Admin de catalogo-ci mediante free.test.mjs. Si cambia el estilo, actualizar su huella en la CSP.

## Primera invitación en certificación

Solo la entrada de certificación atiende el alta en `https://admin-certificacion.studiamatch.com/admin/login?alta=1`. Exige la configuración completa de acceso, la versión exacta de 008 y los dos servicios listos según [preparación privada](../../docs/servicios-007.md). Mantener el registro público desactivado y emitir la invitación únicamente desde Auth de la nueva Free tras autorización. No utilizar enlaces de seguimiento ni incluir direcciones, códigos o credenciales en la consulta.

Botón de la plantilla de invitación, en HTML

```html
<a href="https://admin-certificacion.studiamatch.com/admin/login?alta=1#type=invite&amp;token_hash={{ .TokenHash }}">Aceptar invitación</a>
```

1. Con JavaScript habilitado, abrir el enlace original. El script inicial quita el fragmento antes de montar el formulario. GET no consume la invitación. Solo una confirmación explícita envía el hash de un uso al mismo recurso por POST con origen comprobado y sin cookies. Si el enlace vuelve a abrirse en esa pestaña o recorres su historial, se cierra el formulario sin continuar. Usa una pestaña nueva si aún no aceptaste. Si ya lo hiciste, consulta primero el estado con el responsable.
2. El Worker valida la invitación con Auth, comprueba el usuario invitado, el correo confirmado y la ausencia de factores. El titular elige y confirma una contraseña. El Worker configura el primer TOTP. El navegador dibuja el QR a partir de la matriz generada localmente. No guardar ni compartir la imagen.
3. Introducir seis cifras antes de cinco minutos. Solo un error explícito de contraseña débil o de código equivocado permite otro intento manual con una referencia nueva y cuota. Si hay una interrupción, verificar primero en Auth el estado del usuario y del factor. No volver a enviar automáticamente ni dar por revertida una invitación, una contraseña o un factor ya aceptados.
4. El Worker vuelve a consultar al usuario y exige el mismo sujeto, sesión y factor confirmado, AAL2 y método TOTP. Descarta los tokens sin llamar a logout para preservar la comprobación reciente de AMR. Comprobar esa evidencia de inmediato por el canal privado autorizado. El alta nunca crea sesión de panel ni redirige al panel. El alta exige la reserva previa y su confirmación por CERT_ENROL tras la verificación del factor. Si el servicio falta, el alta queda cerrada.

Las referencias aleatorias de un uso van solo en memoria y cuerpo JSON. El propietario temporal usa un nombre independiente del panel en ADMIN_SESSIONS. Su pérdida invalida el flujo. No registrar cuerpos, cabeceras de Auth o QR. El transporte acepta exclusivamente la API de Auth fijada en servidor, sin redirecciones. El documento usa no-referrer y el POST explícito usa strict-origin para preservar Origin sin enviar ruta ni fragmento. En catalogo-ci, free.test.mjs cubre esta variante junto al ingreso ordinario.

## Puerto privado opcional de certificación

La configuración de login por sí sola mantiene la cola desconectada. La entrada de certificación acepta exclusivamente el servicio privado `CERT_PANEL` con `CERT_PANEL_VERSION` de 008. No admite elegir destino, actor, función ni credenciales por petición. Véase [instalación, separación de roles y retirada](../../docs/operacion-007.md). La sesión valida identidad y cuota antes de cada operación. El SSR recibe solo el detalle y un marcador de un uso. El dueño de la sesión incorpora el formulario y la protección CSRF.


### Recuperación y roles de 007

Solo en certificación con el panel configurado se admite el enlace de recuperación de Auth para una identidad invitada con TOTP ya confirmado. Configurar el botón de esa plantilla sin seguimiento.

```html
<a href="https://admin-certificacion.studiamatch.com/admin/login?recuperar=1#type=recovery&amp;token_hash={{ .TokenHash }}">Recuperar contraseña</a>
```

La solicitud inicial de recuperación corresponde a un canal controlado de Auth. El Worker recibe el enlace, limpia el fragmento y comprueba el código del factor existente antes de permitir un cambio de contraseña con AAL2. No crea factores, membresías o sesión de panel. Tras el cambio se vuelve a ingresar con contraseña y Authenticator. No hay recuperación del factor perdido por correo. Las invitaciones posteriores y la operación de cuentas solo están disponibles para admin. El rol user puede guardar y publicar desde la vista previa. El registro y las variables se describen en [operación privada](../../docs/operacion-007.md).
