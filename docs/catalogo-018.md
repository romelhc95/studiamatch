# Catálogo privado de certificación · 018

## Actualización

Partir de 017 exacta. No es necesario reactivar fuentes o repetir FG2. La migración no cambia capturas, permisos de los clientes, decisiones ni calendario. Añade la vista privada de últimas capturas por institución y curso y un registro de borradores por origen, edición y fecha. Las filas del circuito editorial con igual curso o URL tienen precedencia. Las lecturas corresponden a capturas FG2 identificadas por origen inmutable, institución y curso de la lectura, sin contar índices, errores sin identidad ni comprobaciones FG3.

Coordinar el cambio del lector de base de entrega con la migración nativa. El lector nuevo exige 018 y su inventario firmado, mientras Pages puede esperar desde 017 y exige dos comprobaciones de 018. Conservar HTTPS 008. Verificar la versión del paquete Admin, del lector de BD y, si existen, de los inspectores nocturnos. Conservar el diario. No reintentar ante un acuse incierto. La publicación web requiere su permiso independiente.

## Uso

En Admin con MFA, abrir Todos y filtrar por institución, calidad o estado. Se muestran hasta 20 filas por página. Las capturas completas privadas se clasifican como borrador. Los datos incompletos o cambios de fecha requieren revisión. Una incidencia sin identidad no suma un curso. Usuarios con rol user conservan la cola editorial anterior. El análisis de capturas y sus correcciones están reservados a admin.

Comprobar la fuente antes de corregir nombre, modalidad, duración o descripción y guardar con motivo. La previa usa el renderer privado de la ficha con los valores guardados. Las correcciones no cambian la calidad observada ni autorizan publicación. Solo se aplica el borrador sobre una captura idéntica en fuente, política, huella, campos, edición, fecha y URL, sin cambios intermedios. Si un valor cambia se muestran los nuevos datos y se requiere revisión. El historial permanece accesible aunque se quite la regla. Un origen caducado, una regla ausente o un retiro bloquean la escritura.

Abrir la ficha y desplegar Historial de correcciones. Cada página muestra hasta cinco versiones, con autor y rol históricos, fecha, edición, enlace, motivo y valores anteriores y posteriores de los campos cambiados. Volver al catálogo conserva los filtros y la página mientras siga siendo válida. Si FG2 o FG3 cambian la evidencia durante un guardado, actualizar la ficha y revisar antes de volver a editar.

## Control y retorno

Ejecutar el banco PG17 de Catálogo, incluidas las comprobaciones de 018 y sm_panel. Verificar la cola anterior y los filtros con una sesión nueva. Antes del commit, revertir la transacción cancela toda la 018. Después de instalar, detener el avance ante discrepancias y preservar el historial de correcciones. La inversa Git solo revierte fuentes. Una reversión de BD instalada requiere otra migración revisada.
