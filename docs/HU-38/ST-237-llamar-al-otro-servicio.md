# HU-38 — Vincular la cuenta con una entidad de otro servicio

## ST-237. Llamar al otro servicio al dar de alta un usuario

**Estado:** En revisión

### 1. Descripción

`POST /api/v1/usuarios/` acepta un campo opcional `vinculacion`. Si viene, el alta llama al servicio
externo (contrato en `ST-238-contrato-integracion-externa.md`) para vincular la cuenta recién creada con
una entidad de ese servicio. Sin `vinculacion` (o con `null`) el alta funciona igual que antes y no llama
al externo.

```json
{"nombre": "...", "apellidos": "...", "correo": "...", "telefono": "...",
 "vinculacion": {"tipo_entidad": "chofer", "entidad_id": "<uuid>"}}
```

### 2. Configuración

| Variable | Significado |
|---|---|
| `VINCULACION_URL` | URL del servicio externo. Vacía = no configurado: el alta con `vinculacion` responde 503. |
| `VINCULACION_TIMEOUT` | Segundos de espera (por defecto 5). |
| `VINCULACION_TOKEN` | Token Bearer. Vacío = no se envía la cabecera `Authorization`. |

Pendiente de confirmar con gomez-d: los valores reales de estas tres variables y la autenticación del externo.

### 3. Cambios realizados

| Archivo | Cambio |
|---|---|
| `usuarios/views_admin.py` | `UsuariosView.post` valida `vinculacion` y llama `vincular_entidad`; el esquema OpenAPI documenta la petición y los errores 400, 404, 409 y 503. |
| `usuarios/tests/test_alta_vinculacion.py` | Pruebas nuevas del flujo. |
| `docs/HU-38/ST-237-llamar-al-otro-servicio.md` | Esta documentación. |

Sin migraciones.

### 4. Cómo funciona

1. Se valida el alta y, si hay `vinculacion`, también `tipo_entidad` y `entidad_id` (UUID); si no son válidos, 400 `datos_invalidos` sin crear nada ni llamar al externo.
2. Dentro de la transacción del alta, tras crear el usuario y antes de encolar el aviso, se llama a `vincular_entidad`.
3. Si el externo falla, se revierte todo (no queda usuario ni notificación):

| Externo | Respuesta de la API |
|---|---|
| 404 | 404 `entidad_no_encontrada` |
| 409 | 409 `entidad_ya_vinculada` |
| 400 | 400 `datos_invalidos` (campo `vinculacion`) |
| otro estatus, timeout o sin conexión | 503 `servicio_externo_no_disponible` |

El token y el cuerpo de la respuesta del externo nunca van a logs ni a la respuesta.

### 5. Limitaciones

- **Vinculación huérfana:** la llamada ocurre dentro de la transacción. Si el externo vincula con éxito pero después falla algo local (el aviso, o el commit), la cuenta se revierte pero la vinculación en el externo ya quedó hecha. No hay compensación automática; un reintento del alta con la misma entidad recibiría 409. Habría que desvincular manualmente o agregar una llamada compensatoria.
- La llamada es síncrona: el alta tarda hasta `VINCULACION_TIMEOUT` si el externo está lento, y la transacción permanece abierta durante ese tiempo.

### 6. Verificación

```bash
docker compose run --rm api pytest usuarios/tests/test_alta_vinculacion.py -v
docker compose run --rm api ruff check .
docker compose run --rm api python manage.py makemigrations --check --dry-run
docker compose run --rm api pytest
```
