# ST-237 — Llamar al otro servicio al crear el usuario (HU-38)

**Estado:** borrador para aprobación.
**Origen:** backlog HU-38 (Low, bolsa opcional, Sprint 4 "según proyecto"). Revisa ST-237: gomez-d.
**Parte de:** contrato ST-238 (`docs/HU-38/ST-238-contrato-integracion-externa.md`, rama de gomez-d, ya en esta rama).

## Intención

Si `POST /api/v1/usuarios/` trae `vinculacion {tipo_entidad, entidad_id}`, `ms-usuarios` avisa al servicio
externo para enlazar la cuenta nueva con su registro (ficha). Sin `vinculacion`, el alta no cambia.

## Metas / no metas

- Metas: alta con vinculación atómica (si el externo falla, no queda la cuenta); errores en el formato
  `{codigo, mensaje, campos}`; ninguna URL ni secreto los elige el cliente.
- No metas: idempotencia, reintentos y cola para la vinculación; vincular después del alta; tipos de entidad
  propios de un servicio (el contrato es genérico).
- Anti-meta: que el alta responda 201 sin que el externo haya confirmado.

## Contrato (ST-238, sin cambios)

Petición del cliente: `"vinculacion": {"tipo_entidad": "chofer", "entidad_id": "<uuid>"}` (opcional).
Petición al externo: `{"user_id": "<uuid>", "entidad": {"tipo": "chofer", "id": "<uuid>"}}`.

## Mis decisiones (propuestas; los detalles que ST-238 deja sin confirmar van como settings)

1. **`httpx` con timeout**, como pide el backlog (ST-237: "httpx con timeout"). Es una dependencia nueva:
   se agrega a `requirements.txt` con versión fija. (Antes proponía `requests`, que ya está instalado; el
   backlog manda.)
2. **Settings** (`config/settings.py` y `.env.example`): `VINCULACION_URL` (vacía = no configurada),
   `VINCULACION_TIMEOUT` (5 s por defecto), `VINCULACION_TOKEN` (vacío = sin cabecera; si existe se manda como
   `Authorization: Bearer`). La ruta, la autenticación y el timeout reales los confirma gomez-d.
3. **Dónde:** módulo nuevo `usuarios/vinculacion.py` con `vincular_entidad(usuario, tipo, entidad_id)`;
   `UsuariosView.post` lo llama dentro del `transaction.atomic()` del alta, después de `serializer.save()` y
   antes de `notificar()`. Una excepción revierte la cuenta y el aviso.
4. **Validación:** `vinculacion` se valida con `VinculacionRequestSerializer` (ya existe en
   `usuarios/openapi_vinculacion.py`); `tipo_entidad` vacío o `entidad_id` que no es UUID → 400 `datos_invalidos`.
   El POST usa `AltaUsuarioConVinculacionSchemaSerializer` en `extend_schema`.
5. **Errores** (nuevas clases en `comun/errores.py`, documentadas en `docs/catalogo-errores.md`):

   | Externo responde | La API responde | `codigo` |
   |---|---|---|
   | 404 | 404 | `entidad_no_encontrada` |
   | 409 | 409 | `entidad_ya_vinculada` |
   | 400 | 400 | `datos_invalidos` |
   | timeout, sin conexión, 5xx, otro, o `VINCULACION_URL` vacía | 503 | `servicio_externo_no_disponible` |

6. **Seguridad:** el token y el cuerpo del externo nunca van a logs ni a la respuesta; en el log solo el
   estatus o la clase de la excepción. La bitácora (`alta_usuario`) no cambia.

## Limitación conocida

Si el externo confirma y después falla algo en nuestra transacción, el externo queda con una vinculación de un
usuario que no existe. Sin idempotencia en el contrato, queda como riesgo documentado.

## Pruebas

Alcance: las de esta subtarea cubren el código nuevo. La suite del "servicio simulado" (éxito, ficha inexistente,
ficha ya vinculada) es ST-239 de AngelCanelaaa y no se duplica aquí más allá de lo necesario.
Con `unittest.mock` sobre `httpx.post` (sin red): alta sin `vinculacion` no llama al externo; éxito manda el
cuerpo exacto y la cabecera; 404, 409, 400, timeout, `ConnectionError` y 5xx revierten la cuenta y la
notificación (no quedan `Usuario` ni `Notificacion`); `VINCULACION_URL` vacía → 503; `vinculacion` inválida → 400
sin llamar al externo; el token no aparece en la respuesta ni en los logs.

## Para el constructor

Nombres de helpers y de clases de error, siempre que `vincular_entidad` y los cuatro códigos de error
se llamen como arriba.
