# HU-08 — Cerrar sesión

## ST-95. Registrar el evento de cierre de sesión

**Estado:** Terminada (PR #157)

**Responsable:** David Melgoza (l22420429 · D3vo1)

### 1. Descripción

Cada cierre de sesión exitoso queda en la bitácora de auditoría. `LogoutView` llama a `registrar_evento("logout", ...)` después de revocar el refresh token (ST-94), y el evento se guarda en `EventoAuditoria` (HU-26).

### 2. Archivos modificados

| Archivo | Cambio |
|---|---|
| `usuarios/views.py` | `LogoutView.post` llama a `registrar_evento("logout", request.user, request)` después de `serializer.save()` |

### 3. Evento registrado

| Campo | Valor |
|---|---|
| `accion` | `logout` |
| `resultado` | `ok` |
| `usuario` | El usuario del access token |
| `ip` / `user_agent` | Tomados del request |
| `detalles` | Vacío. No se guarda el refresh ni el access. |

### 4. Reglas

- Solo se registra cuando el refresh se revocó correctamente. Si falta el refresh, es inválido o es de otro usuario, la vista responde con error antes de registrar.
- Cerrar sesión dos veces responde `200` en ambas y registra un evento en cada una.
- Si guardar el evento falla, `registrar_evento()` lo anota en el log y el logout responde `200` de todos modos.

### 5. Criterio de aceptación de HU-08 que cubre

| Criterio | Cobertura |
|---|---|
| El cierre queda en la bitácora | `LogoutView.post` → `registrar_evento("logout")`. Pruebas en ST-96 (`usuarios/tests/test_logout_flujo.py`). |