# Catálogo de códigos de error
 
Toda respuesta de error de la API tiene esta forma:
 
```json
{"codigo": "datos_invalidos", "mensaje": "Revisa los datos enviados.", "campos": {"email": ["Este correo ya está registrado."]}}
```
 
- `codigo`: identificador estable para que el frontend decida qué hacer. Nunca cambia de nombre.
- `mensaje`: texto en español para mostrar a la persona.
- `campos`: solo en errores de validación; cada campo con su lista de mensajes.
 
| Código | HTTP | Cuándo | Qué debe hacer el frontend |
| --- | --- | --- | --- |
| `datos_invalidos` | 400 | Falta un campo o tiene formato incorrecto | Mostrar cada mensaje junto a su campo |
| `codigo_invalido` | 400 | El código de 6 dígitos no coincide | Pedir que lo revise; quedan intentos |
| `codigo_expirado` | 400 | El código venció, ya se usó o agotó sus 5 intentos | Ofrecer pedir otro |
| `no_autenticado` | 401 | La petición no trae token | Ir al login |
| `credenciales_invalidas` | 401 | Correo, teléfono o contraseña incorrectos (no dice cuál) | Mostrar el mensaje genérico |
| `token_invalido` | 401 | Token vencido, alterado, en lista negra o de una sesión cerrada | Renovar con el refresh o ir al login |
| `token_google_invalido` | 401 | El ID token de Google es inválido, venció, es de otra app o el correo no está verificado | Volver a mostrar el botón de Google |
| `sin_permiso` | 403 | El rol no permite la acción | Ocultar la opción |
| `cuenta_pendiente` | 403 | Contraseña correcta pero la cuenta no se ha activado | Llevar a la pantalla de activación |
| `cuenta_inactiva` | 403 | El administrador desactivó la cuenta | Indicar que contacte al administrador |
| `cuenta_bloqueada` | 403 | 5 intentos fallidos; bloqueo de 15 minutos | Indicar que espere |
| `unico_administrador` | 403 | El único administrador activo intenta eliminar su cuenta | Pedirle que nombre a otro administrador antes |
| `debe_cambiar_password` | 403 | Tiene contraseña temporal | Llevar a cambiar la contraseña |
| `no_encontrado` | 404 | La ruta o el recurso no existen | Mostrar "no encontrado" |
| `metodo_no_permitido` | 405 | Método HTTP equivocado | Error de programación del cliente |
| `demasiados_intentos` | 429 | Se rebasó el límite de solicitudes; trae `Retry-After` | Esperar los segundos indicados |
| `error_interno` | 500 | Error inesperado del servidor; queda en el log | Mostrar "intenta más tarde" |
| `google_no_configurado` | 503 | Falta `GOOGLE_CLIENT_ID` o no se pudo consultar a Google | Ocultar el botón de Google o mostrar "intenta más tarde" |
| `dos_factores_ya_activo` | 400 | La verificación en dos pasos ya está activa en la cuenta | Informar que ya está activa; no repetir la activación |
| `dos_factores_no_iniciado` | 400 | Se intentó confirmar sin haber solicitado antes la activación | Llevar al paso de activación (`POST /api/v1/auth/2fa/activar/`) |
| `entidad_no_encontrada` | 404 | El servicio externo no conoce la entidad indicada | Pedir que revise el identificador de la entidad |
| `entidad_ya_vinculada` | 409 | La entidad ya está vinculada a otro usuario | Informar y pedir otra entidad |
| `servicio_externo_no_disponible` | 503 | El servicio externo no respondió, falló o no está configurado | Mostrar "intenta más tarde" y reintentar |

Las clases de Python que producen cada código están en `comun/errores.py`.
