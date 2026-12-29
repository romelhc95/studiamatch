# Protocolo de aceptación · Portal y certificación 007

Aplicar a una única copia del candidato. Iniciar con PG17 desechable, las seis migraciones exactas, 28 perfiles de prueba inactivos y el recibo anterior. Instalar 007 y comprobar las 26 tablas con RLS forzada. Instalar 008 antes de conectar los servicios. Exigir 28 tablas protegidas y verificar los cinco ámbitos según [transporte 008](servicios-007.md#transporte-008). Usar datos sintéticos, reloj simulado solo para las rondas, dos sesiones aisladas y un visitante separado. Los puertos de Auth, cuota, lectura web, enriquecimiento y correo se prueban con dobles. Nunca usar el ensayo con una base de servicio.

Registrar por caso la versión de código, resultado HTTP, estado leído de nuevo en PG, eventos y capturas saneadas. En los rechazos comprobar también la ausencia de efectos. Esta lista define las comprobaciones para QA. El informe de cada ejecución indica la cobertura efectiva.

| Caso | Acción y resultado exigido |
|---|---|
| A01 | Contrastar destino, destinatario, nombre de trabajo y plazo de Auth. Hacer competir dos reservas iniciales. Exigir una sola reserva y ninguna alta antes de MFA. |
| A02 | Abrir invitación, comprobar eliminación del fragmento, contraseña y TOTP. Verificar el alta una sola vez y el ingreso ordinario posterior con MFA. |
| A03 | Desde administración invitar a cada rol. Rechazar duplicación, cancelación, uso repetido e invitación emitida vencida. Sin evidencia vigente del plazo de Auth debe haber cero envíos. |
| A04 | Probar invitación sin sesión, con AAL1 y como editor. En los tres casos impedir la reserva y el envío. |
| A05 | Cambiar rol, suspender y reactivar por nombre y código. La sesión anterior pierde autoridad. Exigir MFA nuevo y evento de gestión con operador y sujeto. |
| A06 | Intentar dos degradaciones cruzadas simultáneas y una contra la cuenta propia. Mantener un administrador activo. |
| A07 | Recuperar contraseña sin sustituir TOTP ni conceder acceso al panel durante la recuperación. |
| A08 | Con ambos roles cotejar correo propio, nombre, rol, filtros, total, páginas y los 13 campos. Rechazar cambios de identidad o de origen por formulario. |
| A09 | Guardar, revisar y confirmar por separado como editor y administrador. Validar la misma edición y revisión y rechazar una referencia superada. |
| A10 | Como administrador cambiar calidad, retirar y archivar. Revisar eventos e impedir la reaparición por reingesta. Rechazar estas acciones como editor. |
| A11 | Sustituir configuración del enriquecedor y comprobar el modelo seleccionado con un doble. El valor de la clave nunca se devuelve. |
| A12 | Pausar, cambiar horario y reanudar FG1, FG2 y FG3. Exigir una sola admisión por ventana y cero lecturas ante rechazo. Comprobar que las otras 27 instituciones siguen inactivas. |
| A13 | Autorizar solo el par de ensayo, aprobar, registrar una solicitud y verificar dos avisos independientes tras confirmar la transacción. Solo administración consulta la bandeja. |
| A14 | Simular 503 y rondas 404 o 410 a 259199, 259200 y 259201 segundos. Diferenciar ocultación preventiva y baja terminal. Una URL independiente debe conservarse. |
| A15 | En escritorio y móvil comprobar avisos en la URL de trabajo, foco, retorno y salida. Sin datos privados en enlaces ni pantallas de acuse separadas. |
| A16 | Abrir la fuente desde el primer enlace de edición. Cotejar texto y destino de la URL y conservar el formulario. Sin fuente acreditada no ofrecer enlace. |
| A17 | Guardar dos campos y cambiar uno con otro editor. Reconstruir tres diferencias con valor anterior, posterior, nombre y código estables, rol histórico, fecha y procedencia FG2. |
| A18 | Contrastar General y Requisitos de la previa y la publicación en dos anchos y dos variantes de contenido. Excluir controles privados del área de comparación. La previa no admite contacto. |
| A19 | Usar motivo vacío, evidencia vencida, conflicto y sesión suspendida. Interrumpir la auditoría al confirmar con cada rol y exigir 503, aviso en el panel y ninguna decisión nueva ni reintento. |
| A20 | Confirmar con otro responsable y motivo propio. Identificar decisor y autores por separado. Repetir la referencia y comprobar una sola decisión, sin datos de gestión en público. |
| A21 | Guardar un nuevo borrador sin sustituir lo aprobado. Al publicarlo comparar cambios recientes e historia completa, conservando atribución tras suspender al editor. |

## Límites

El piloto de escritura admite una institución y una edición por alta de curso. La lectura dinámica separa las ediciones ya acreditadas de un curso y conserva la hermana al retirar una fecha. Para gestionar varias fechas del mismo curso desde el editor falta una selección explícita de edición. La desactivación de una fuente puede afectar a todas sus fechas con la misma URL.

El permiso dinámico se fija por separado a proyecto de certificación, institución, huella del par, origen y ventana. Solo se admiten decisiones y evidencias vigentes. Una lista estática vacía no concede ese permiso. Sin servicios y configuración privados se mantiene el cierre descrito en [operación](operacion-007.md). La integración local no acredita entrega externa de invitaciones, DNS, permisos efectivos de un destino, custodia de secretos en servicio, cuotas reales, correo ni operación programada.
