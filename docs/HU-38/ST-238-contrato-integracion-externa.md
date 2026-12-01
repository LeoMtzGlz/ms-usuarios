# ST-238 – Definir el contrato genérico de integración y documentarlo en OpenAPI

**Estado:** En revisión
**Responsable:** Daniel Gómez Villaseñor (gomez-d)
**Subtarea:** ST-238

## Descripción

Se definirá el contrato genérico que permitirá vincular una cuenta de `ms-usuarios` con un registro administrado por otro microservicio.

La vinculación se solicitará durante el alta de usuarios mediante el endpoint `POST /api/v1/usuarios/`. El diseño deberá mantener a `ms-usuarios` independiente de las entidades y reglas de negocio de los servicios consumidores, permitiendo reutilizar la integración en distintos proyectos.

Cuando no se proporcione información de vinculación, el alta conservará su comportamiento actual.

## Contrato de integración

La petición al endpoint de alta incluirá un objeto opcional `vinculacion`:

```json
{
  "vinculacion": {
    "tipo_entidad": "chofer",
    "entidad_id": "uuid-de-la-entidad"
  }
}
```

- `tipo_entidad`: identificador genérico del tipo de registro que se desea vincular.
- `entidad_id`: UUID del registro administrado por el servicio externo.
- `vinculacion`: objeto opcional; su omisión no modifica el flujo actual de alta.

El cliente no proporcionará la URL ni seleccionará directamente el servicio externo. La dirección se configurará del lado de `ms-usuarios`.

El adaptador de integración enviará al servicio externo la siguiente estructura:

```json
{
  "user_id": "uuid-del-usuario",
  "entidad": {
    "tipo": "chofer",
    "id": "uuid-de-la-entidad"
  }
}
```

El servicio externo almacenará el `user_id` como referencia, sin establecer una llave foránea hacia la base de datos de `ms-usuarios`.

## Implementación

- Se documenta el objeto opcional `vinculacion` en el esquema de petición de `POST /api/v1/usuarios/`.
- Se definen esquemas reutilizables para los datos de vinculación, la entidad externa y las respuestas de error.
- Se publican los esquemas `EntidadVinculable` y `SolicitudVinculacionExterna` en `components.schemas` del documento OpenAPI generado mediante `APPEND_COMPONENTS` de drf-spectacular.
- Se incluyen ejemplos de petición con y sin vinculación.
- Se documenta el formato estándar de errores `{codigo, mensaje, campos}`.
- La omisión de `vinculacion` conserva el comportamiento habitual del alta de usuarios.
- El adaptador envía al servicio externo un payload con `user_id` y `entidad`, que contiene `tipo` e `id`.
- La comunicación externa utiliza `VINCULACION_URL` para configurar la dirección del servicio, `VINCULACION_TIMEOUT` para establecer el tiempo límite (5 segundos por defecto) y `VINCULACION_TOKEN` para configurar opcionalmente el token Bearer.
- Cualquier respuesta HTTP 2xx del servicio externo se considera exitosa.
- Los errores de la integración se traducen de la siguiente manera:
  - `400`: datos inválidos (`datos_invalidos`).
  - `404`: entidad no encontrada (`entidad_no_encontrada`).
  - `409`: entidad ya vinculada (`entidad_ya_vinculada`).
  - `503`: servicio externo no disponible, incluyendo fallos de conexión y respuestas con estados HTTP distintos de los contemplados (`400`, `404` y `409`).
- La respuesta de alta exitosa de `ms-usuarios` utiliza HTTP `201`; este resultado es independiente del código HTTP recibido del servicio externo.
- Se conservan los permisos y mecanismos de autenticación existentes para el endpoint de alta.

### Acuerdos pendientes con el equipo externo

- Ruta definitiva del endpoint del servicio externo.
- Mecanismo de autenticación entre microservicios.
- Confirmación del formato de la respuesta exitosa.
- Acuerdo sobre idempotencia y mecanismo de compensación ante fallos.
- Confirmación del timeout y de las condiciones de disponibilidad acordadas entre ambos equipos. Actualmente, `ms-usuarios` utiliza un valor predeterminado de 5 segundos, configurable mediante `VINCULACION_TIMEOUT`.

Los detalles pendientes no se consideran acuerdos definitivos y deberán confirmarse con el equipo responsable del servicio externo.


## Resultado

Se cuenta con un contrato genérico documentado para solicitar la vinculación de una cuenta de `ms-usuarios` con una entidad administrada por otro microservicio.

La documentación y los esquemas OpenAPI permiten identificar:

- Los datos que recibe `ms-usuarios` durante el alta de usuarios.
- La estructura que el adaptador envía al servicio externo.
- Los errores que puede devolver la integración y su correspondencia con los códigos HTTP.
- La configuración del timeout y del mecanismo opcional de autenticación.
- Los acuerdos que siguen pendientes de confirmación con el equipo del servicio externo.

Los esquemas `EntidadVinculable` y `SolicitudVinculacionExterna` están publicados en `components.schemas` del documento OpenAPI.

El alcance de esta subtarea es la documentación del contrato. La implementación de la comunicación HTTP corresponde a ST-237 y las pruebas con el servicio simulado corresponden a ST-239.

## Validaciones

- `docker compose run --rm api ruff check .`: aprobado; todos los checks pasaron.
- `docker compose run --rm api python manage.py makemigrations --check --dry-run`: aprobado; no se detectaron cambios en las migraciones.
- `docker compose run --rm api python manage.py migrate`: aprobado; no había migraciones pendientes por aplicar.
- `docker compose run --rm api pytest`: aprobado; 1105 pruebas pasaron y 1 quedó como `xfail` (fallo esperado). No hubo pruebas fallidas.
- `git diff --check`: aprobado; no se detectaron errores de espacios en blanco ni de formato en el diff.
- Generación del esquema OpenAPI: ejecutada correctamente.
- Publicación de `EntidadVinculable` y `SolicitudVinculacionExterna` en `components.schemas`: verificada.
- Validación global del esquema OpenAPI con `--validate`: ejecutada; reportó 1 advertencia y 30 errores (10 únicos) relacionados con la inferencia de esquemas en otras vistas del proyecto. No se considera una validación global limpia y esos problemas son ajenos al alcance de ST-238.
