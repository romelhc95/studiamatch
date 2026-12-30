# Horarios semanales de certificación · 012

## Desde Administración

1. Con sesión de Admin y segundo factor vigente, abre **Administrar portal → Horarios de los flujos**. Cada tarjeta muestra el estado y la ventana del flujo elegido.
2. Pulsa **Editar** en FG1 (descubrimiento), FG2 (extracción) o FG3 (seguimiento). En **Semanal** elige uno o más días y una hora de Lima común a esos días, entre 00:00 y 23:59. Para una frecuencia diaria marca los siete días.
3. **En pausa** conserva el horario y bloquea nuevas admisiones. Para reanudar usa **Disponible con orden**. Guardar en **Manual** quita los días y la hora. **Cancelar** descarta la edición.
4. Escribe el motivo, de 8 a 1000 caracteres y sin datos de contacto. Guarda y comprueba el aviso y la tarjeta. Si falta confirmación o cambió la revisión, vuelve a leer el estado antes de tomar otra decisión. El portal no repite el envío.

La fecha prevista es el siguiente inicio estrictamente futuro en `America/Lima`. En pausa o en modo manual no se calcula. **Última ventana usada** indica la fecha de una admisión programada. No acredita que el trabajo terminara ni recoge órdenes manuales.

## Contrato y límites

En certificación cada ejecución requiere una orden autorizada. El conductor sigue siendo manual. Esta entrega no instala un temporizador, no habilita fuentes ni inicia trabajos. La pausa tampoco cancela operaciones en curso.

La admisión programada comprueba el día ISO y el minuto local de la estación, además de los controles existentes. Solo puede consumir una ventana por fecha local y estación, incluso si se cambia la hora ese día. La vía manual conserva los requisitos de autorización, origen, cuota y pausa.

El panel envía `days` con enteros distintos del 1 (lunes) al 7 (domingo) y `minute` entre 0 y 1439. Manual envía `[]` y `null`. La base conserva los días en `flow_control.week_mask`, con lunes en el bit menos significativo. Las horas diarias anteriores mantienen los siete días. La revisión privada liga estación y versión de configuración. El mismo bloqueo protege la actualización y su auditoría, que incluye actor, motivo, estación, revisión anterior, días, minuto y pausa. Un cambio de motor de FG2 también invalida una edición pendiente de su horario.

## Instalación y comprobación

Aplicar por la vía nativa de certificación después de [011](calidad-011.md). La migración exige historial e inventario exactos. El transporte permanece en 008. Durante la propagación se admite el marcador de esquema 011 hasta ver 012 y se exigen dos lecturas consecutivas de `20261230023941` antes de continuar. Publicar el Admin actualizado después de la base. Un cliente anterior puede leer los campos anteriores, pero su escritura de horarios sin revisión y días se rechaza para proteger la semana guardada.

En el entorno de pruebas de CI con PostgreSQL 17 desechable, Node y las dependencias de la cola, ejecutar desde una copia limpia.

```sh
bash tests/pg17/compile-queue.sh tests/compiled
bash tests/pg17/run.sh
node --test tests/catalogo/migraciones.test.mjs
```

El banco de Admin compila y ejecuta `admin/cloudflare/free.test.mjs`. El banco PG17 comprueba también la actualización desde 011 con dos proveedores sintéticos, la contención entre ediciones y las ventanas de los tres flujos.

Un error dentro de la migración revierte la operación. Tras confirmarse 012, conservar el historial y corregir por migración posterior. Una vuelta de la interfaz anterior suspende la escritura de horarios desde ese cliente.
