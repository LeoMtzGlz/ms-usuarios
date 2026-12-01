# T-11 — Controlar las cuotas gratuitas de cada canal

## ST-58. Pruebas de límite

**Estado:** En revisión
**Responsable:** l22420429

### 1. Descripción

Pruebas de la lógica de ST-57 (`antes_de_enviar()` y `canales_en_espera()` en `notificaciones/worker.py`):
se simula que cada canal ya llegó a su límite diario y se comprueba qué hace el worker con las
notificaciones pendientes.

Para simular el límite se crean notificaciones `enviada` con fecha de hoy, que es lo que cuenta
`contar_envios_hoy()` (ST-56). Los límites se bajan a 2 con el fixture `settings` (igual que cambiar
`LIMITE_DIARIO_CORREO` y `LIMITE_DIARIO_WHATSAPP` en el `.env`). Cada canal usa su propio canal falso,
así se ve por dónde salió cada notificación. No se llama a ningún proveedor real.

### 2. Casos cubiertos

Archivo: `notificaciones/tests/test_limite_diario.py` (16 pruebas).

| Canal | Situación | Resultado esperado |
|---|---|---|
| WhatsApp | Con cupo | Sale por WhatsApp al teléfono. |
| WhatsApp | Al límite | El código sale por correo al email; la notificación queda con `canal=correo`. |
| WhatsApp | Al límite | Ese envío cuenta para el límite del correo, no para el de WhatsApp. |
| WhatsApp | Se llena a mitad del lote | La primera sale por WhatsApp y la segunda por correo (con su log). |
| Correo | Con cupo | Sale. |
| Correo | Al límite | Queda `pendiente` sin sumar intentos, sin error, con su `creado_en` y su código. |
| Correo | Se llena a mitad del lote | Una enviada y una pospuesta. |
| Correo | Al límite, tres ciclos | Una sola advertencia en el log ese día. |
| Correo | Al límite | WhatsApp y consola siguen saliendo. |
| Correo | Al límite con lote de 2 y 3 correos más viejos | Los correos en espera no ocupan el lote: sale la de WhatsApp. |
| Ambos | Al límite | Las dos esperan; la de WhatsApp no se cambia a correo; advertencia en el log. |
| Ambos | WhatsApp lleno y al correo le queda 1 | La primera se desvía a correo y la segunda espera como WhatsApp. |
| Consola | Límites en 0 | Sale igual: consola no tiene límite. |
| Día siguiente | Envíos de ayer | No cuentan: ambos canales salen normal. |
| Día siguiente | Correo que esperó | Sale al cambiar el día, sin intentos sumados. |
| Día siguiente | Código que venció mientras esperaba | Se marca `fallida` sin enviarse y se vacía el contexto (regla de T-10). |

Se comprobó que las pruebas detectan errores en la lógica: al cambiar `>=` por `>` en
`limite_alcanzado()`, al quitar la exclusión del lote, al repetir la advertencia o al no desviar
WhatsApp a correo, fallan entre 1 y 11 pruebas.

### 3. Cambios realizados

| Archivo | Cambio |
|---|---|
| `notificaciones/tests/test_limite_diario.py` | Pruebas nuevas. Reutiliza `CanalFalso`, `crear` y el fixture `plantillas` de `test_worker.py`. |
| `docs/T-11/ST-58-pruebas-de-limite.md` | Esta documentación. |

No se tocó código de la aplicación, modelos, migraciones ni `settings.py`.

### 4. Notas

- `_avisos_de_limite` (los avisos ya dados) vive en memoria del módulo; un fixture lo vacía antes y
  después de cada prueba para que no se contaminen entre sí.
- El logger `svc` tiene `propagate=False`; las pruebas del log lo activan con `monkeypatch`, como en
  `test_worker.py`.
- El cambio de día se simula moviendo `actualizado_en` de los envíos a ayer (sin librerías nuevas).

### 5. Verificación

```bash
docker compose run --rm api ruff check .
docker compose run --rm api python manage.py makemigrations --check --dry-run
docker compose run --rm api pytest notificaciones/tests/test_limite_diario.py
docker compose run --rm api pytest
```
