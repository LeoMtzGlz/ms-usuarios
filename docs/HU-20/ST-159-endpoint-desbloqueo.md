# HU-20 — Desbloquear una cuenta bloqueada

## ST-159. Crear el endpoint de desbloqueo

**Estado:** Completada  
**Responsable:** López Rivas Estefanía (l21420212)  
**Revisa:** Téllez José de Jesús (st-160 continúa con la prueba de que después de desbloquear puede entrar)

### 1. Descripción

Se creó `POST /api/v1/usuarios/{id}/desbloquear/`, solo para administradores. Desbloquea una cuenta bloqueada por intentos fallidos de inicio de sesión (django-axes, HU-25) para que el usuario no tenga que esperar los 15 minutos si el administrador ya confirmó que es él.

Usa **axes reset** para ese usuario: borra sus intentos fallidos (`AccessAttempt`) y con eso reinicia el contador. La acción queda en la bitácora.

Depende de HU-25 (bloqueo con django-axes), HU-16 (`usuarios/bloqueos.py`, que define cuándo una cuenta está bloqueada) y T-13 (permisos), ya integradas en `development`.

### 2. Cambios realizados

| Archivo | Cambio |
|---|---|
| `usuarios/views_desbloqueo.py` | Nuevo: `DesbloquearUsuarioView` y las funciones `identificadores_axes()` y `desbloquear()` |
| `usuarios/urls_admin.py` | Una importación y una ruta, marcadas con `# t-20/st-159` |
| `usuarios/tests/test_autorizacion_endpoints.py` (st-129) | Una línea en `RUTAS_PROTEGIDAS`, marcada con `# t-20/st-159` |
| `usuarios/tests/test_desbloquear_usuario.py` | Nuevo: 19 pruebas |

No se modificó ningún modelo ni se creó ninguna migración.

### 3. Uso

```http
POST /api/v1/usuarios/6f1c…/desbloquear/
Authorization: Bearer <token de administrador>
```

Respuesta `200`:

```json
{"id": "6f1c…", "bloqueada": false, "intentos_reiniciados": 1}
```

| Caso | Respuesta |
|---|---|
| Cuenta bloqueada | `200`, `intentos_reiniciados` mayor que 0 |
| Cuenta que no estaba bloqueada | `200`, `intentos_reiniciados: 0` |
| Sin token | `401 no_autenticado` |
| No es administrador | `403 sin_permiso` |
| El usuario no existe | `404 no_encontrado` |
| Otro método distinto de POST | `405 metodo_no_permitido` |

### 4. Cómo funciona

- **Axes reset:** se llama a `axes.utils.reset(username=...)`, que borra los `AccessAttempt` con ese identificador desde cualquier IP.
- **Mismo criterio que el listado:** los intentos se buscan igual que `usuarios/bloqueos.py` (HU-16) decide si una cuenta está bloqueada: por el correo sin importar mayúsculas o por el teléfono. Axes normalmente guarda el correo en minúsculas (`usuarios/axes.py`), pero si quedó con otras mayúsculas también se reinicia, y así el listado deja de mostrar la cuenta como bloqueada.
- **Sin teléfono:** si la cuenta no tiene teléfono no se compara por teléfono, para no borrar intentos que Axes guardó sin identificador.
- **`bloqueada` en la respuesta:** se calcula con `usuarios/bloqueos.py` después del reset, no se supone.
- **Solo esa cuenta:** los intentos de otras cuentas no cambian.
- **No cambia la cuenta:** no toca contraseña, estado, rol ni sesiones; solo los intentos fallidos.
- **Bitácora:** se registra `usuario_desbloqueado`, con el mismo criterio que `password_restablecido` (st-156): el evento es del administrador y lleva `desbloqueado_id` e `intentos_reiniciados`.
- **Swagger:** documenta las respuestas 200, 401, 403 y 404.

### 5. Pruebas

```bash
docker compose run --rm api pytest usuarios/tests/test_desbloquear_usuario.py -v
```

Resultado: **19 passed**.

| Grupo | Pruebas |
|---|---|
| Desbloqueo | Cuenta bloqueada por el login real (Axes habilitado); intentos con su teléfono; intentos desde varias IP; correo de la cuenta con mayúsculas; intentos guardados con otras mayúsculas; sin teléfono no borra intentos sin usuario; no toca otras cuentas; si no estaba bloqueada responde 200 con 0; no cambia los datos de la cuenta |
| Bitácora | Registra quién desbloqueó y a quién; si el usuario no existe no hay evento |
| Permisos | Sin token 401; cliente y operativo 403 sin desbloquear; usuario inexistente 404; GET, PUT, PATCH y DELETE 405 |

Que después de desbloquear el usuario pueda iniciar sesión con el login real es la prueba de la st-160.

### 6. Resultado

El administrador puede desbloquear una cuenta bloqueada por intentos fallidos con `POST /api/v1/usuarios/{id}/desbloquear/`: se reinician sus intentos con axes reset y la acción queda en la bitácora.
