# HU-19 — Dar una contraseña temporal nueva a un usuario operativo

## ST-156. Crear el endpoint POST /usuarios/{id}/restablecer-password/

**Estado:** En revisión  
**Responsable:** Cervantes Mujica Sergio Octavio (l22420416)  
**Revisa:** Ortiz Sierra Ludwig Iván (st-157 continúa con las pruebas de punta a punta)

### 1. Descripción

Se creó `POST /api/v1/usuarios/{id}/restablecer-password/`, solo para administradores. Genera una contraseña temporal nueva
para quien olvidó la suya, aunque no tenga correo ni WhatsApp a la mano. La contraseña se devuelve **una sola vez** en la
respuesta; la anterior deja de servir, las sesiones abiertas se cierran y la persona debe cambiarla al entrar.

Reutiliza `generar_contrasena_temporal()` de HU-15 (`usuarios/contrasenas.py`): misma longitud y mismas reglas que la
contraseña del alta.

### 2. Cambios realizados

| Archivo | Cambio |
|---|---|
| `usuarios/views_admin.py` | Una importación y, al final, `RestablecerPasswordUsuarioView`, marcadas con `# t-19/st-156` |
| `usuarios/urls_admin.py` | Una importación y una ruta, marcadas con `# t-19/st-156` |
| `usuarios/tests/test_autorizacion_endpoints.py` | La nueva ruta en `RUTAS_PROTEGIDAS` (la matriz de ST-129 falla si una ruta no está clasificada) |
| `usuarios/tests/test_restablecer_password_usuario.py` | Nuevo: 28 pruebas |
| `README.md`, `docs/HU-13/ST-127-matriz-endpoint-rol.md` | Una fila en la matriz endpoint × rol |

No se modificó ningún modelo ni se creó ninguna migración.

### 3. Uso

```http
POST /api/v1/usuarios/{id}/restablecer-password/
Authorization: Bearer <token de administrador>
```

No lleva cuerpo. Respuesta `200`:

```json
{"id": "6f1c…", "contrasena_temporal": "k7#Qm2vXr-9P"}
```

La respuesta lleva `Cache-Control: no-store`: la contraseña no debe quedar en cachés.

| Caso | Respuesta |
|---|---|
| Sin token | `401 no_autenticado` |
| No es administrador | `403 sin_permiso` |
| Administrador con contraseña temporal | `403 debe_cambiar_password` |
| El usuario no existe | `404 no_encontrado` |
| La cuenta ya fue eliminada (anonimizada, HU-23) | `400 datos_invalidos`: "Esta cuenta fue eliminada; no se le puede dar una contraseña." |
| Otro método distinto de `POST` | `405 metodo_no_permitido` |

Funciona con cualquier rol y estado de cuenta, salvo las eliminadas.

### 4. Cómo funciona

En un solo guardado (`update_fields`), la vista:

- guarda la contraseña nueva con `set_password()` (hash Argon2; el texto nunca se guarda);
- pone `debe_cambiar_password=True`: con ese claim en el token, todo endpoint responde `403 debe_cambiar_password` salvo
  `cambiar-password` (HU-12);
- incrementa `token_version`: el refresh token emitido con la contraseña anterior ya no renueva (`401 token_invalido`).

> **Limitación conocida, fuera de esta subtarea.** El proyecto solo compara `token_version` al **renovar** (`usuarios/tokens.py`),
> no en cada petición. Un access token ya emitido sigue funcionando hasta que vence (15 minutos) y todavía trae
> `debe_cambiar_password=false`. Ocurre igual en cualquier otro flujo que incremente `token_version` sin desactivar la cuenta.
> Cerrarlo del todo exige validar `token_version` en la autenticación de todos los endpoints.

**Bitácora.** Registra el evento `password_restablecido` con el mismo criterio que `alta_usuario` y `usuario_editado`:
`usuario_id` es el **administrador** que lo hizo y `detalles` lleva solo `{"restablecido_id": "<id de la cuenta>"}`. La
contraseña nunca va a `detalles` (ni a `user_agent`); además `limpiar_detalles()` oculta cualquier clave que contenga
`password` o `contrasena`.

**No envía ningún aviso.** HU-19 es para quien no tiene correo ni WhatsApp; el administrador le entrega la contraseña
directamente.

**Cuentas eliminadas.** `anonimizar_usuario()` deja la contraseña inutilizable (HU-23 / ST-172). Si el endpoint le diera una
contraseña temporal a una de esas cuentas, ese contrato se rompería, así que responde `400` y no cambia nada.

### 5. Pruebas

```bash
docker compose run --rm api pytest usuarios/tests/test_restablecer_password_usuario.py -v
```

| Prueba | Criterio de HU-19 |
|---|---|
| `test_responde_200_con_el_id_y_la_contrasena_temporal`, `test_la_contrasena_no_vuelve_a_aparecer_en_otras_respuestas`, `test_no_permite_guardar_la_respuesta_en_cache` | CA1: se devuelve una sola vez |
| `test_usa_el_generador_de_la_contrasena_temporal_de_hu_15`, `test_cada_llamada_genera_una_contrasena_distinta` | Reutiliza el generador de HU-15 |
| `test_guarda_la_contrasena_temporal_con_hash`, `test_la_contrasena_anterior_deja_de_funcionar` | CA2: la anterior deja de funcionar |
| `test_cierra_sus_sesiones` | CA2: se cierran sus sesiones (`token_version += 1`, que invalida el refresh) |
| `test_debe_cambiarla_al_entrar` | CA3: debe cambiarla al entrar |
| `TestBitacora` (3 pruebas) | CA4: queda en la bitácora, sin la contraseña |
| `TestPermisosYRutas` | 401, 403, 404 y 405 |
| `test_una_cuenta_eliminada_no_recibe_contrasena` | Cuenta anonimizada (HU-23) |

Que la contraseña anterior falle en el **inicio de sesión real**, que la temporal entre y obligue a cambiarla, y que el
refresh anterior no renueve, son las pruebas de punta a punta de **ST-157**.
