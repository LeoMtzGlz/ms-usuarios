# HU-08 — Cerrar sesión

## ST-96. Pruebas de logout

**Estado:** En revisión

**Responsable:** David Melgoza (l22420429 · D3vo1)

**Rama:** `t-08/st-96`

### 1. Descripción

Pruebas de aceptación de HU-08 con sesiones reales: cada sesión sale de `POST /api/v1/auth/login/` y la renovación usa `POST /api/v1/auth/token/renovar/`, como lo hace la app. También comprueban que el cierre de sesión queda en la bitácora (ST-95).

Complementan a `usuarios/tests/test_logout.py` (ST-94), que ya prueba las validaciones del endpoint con tokens generados a mano. No se repiten esos casos.

### 2. Archivos

| Archivo | Cambio |
|---|---|
| `usuarios/tests/test_logout_flujo.py` | Nuevo: 13 pruebas |
| `docs/HU-08/ST-96-pruebas-logout.md` | Este documento |
| `docs/HU-08/ST-95-evento-logout.md` | Estado a Terminada y nombre del responsable |

No se modificó código de la aplicación.

### 3. Qué se prueba

| Prueba | Qué comprueba |
|---|---|
| `test_tras_logout_el_refresh_del_login_no_renueva` | El refresh que entregó el login responde 401 `token_invalido` al renovar después del logout |
| `test_logout_con_el_refresh_ya_renovado` | Con rotación (ST-89), cerrar sesión con el refresh nuevo lo revoca; el del login tampoco renueva |
| `test_logout_solo_cierra_la_sesion_de_ese_refresh` | Con dos dispositivos, el logout en uno no cierra el otro (cerrar todas es HU-09) |
| `test_logout_repetido_no_falla_y_registra_cada_cierre` | Dos logout con el mismo refresh responden 200 y dejan dos eventos |
| `test_logout_registra_el_evento_con_usuario_ip_y_user_agent` | El evento `logout` guarda usuario, resultado `ok`, IP, user agent y detalles vacíos |
| `test_el_evento_de_logout_no_guarda_tokens` | Ni el access ni el refresh aparecen en el evento |
| `test_un_logout_rechazado_no_registra_evento_ni_revoca` (5 casos) | Sin access (401), sin refresh (400), refresh inválido (401), refresh de otro usuario (403) y access usado como refresh (401): no hay evento y ningún refresh queda revocado |
| `test_si_falla_la_bitacora_el_logout_responde_200_y_revoca` | Si no se puede guardar el evento, el logout responde 200 y el refresh queda revocado |
| `test_el_admin_ve_el_logout_en_la_bitacora` | El evento aparece en `GET /api/v1/auditoria/?accion=logout` para el administrador |

### 4. Criterios de aceptación de HU-08

| Criterio | Pruebas |
|---|---|
| Después del logout el refresh no renueva | `test_tras_logout_...`, `test_logout_con_el_refresh_ya_renovado` |
| Logout repetido no falla | `test_logout_repetido_no_falla_y_registra_cada_cierre` |
| Un refresh de otro usuario responde 403 | `test_un_logout_rechazado_...[refresh_de_otro_usuario]` |
| El cierre queda en la bitácora | `test_logout_registra_el_evento_...`, `test_el_admin_ve_el_logout_en_la_bitacora` |

### 5. Cómo correrlas

```bash
docker compose run --rm api pytest usuarios/tests/test_logout_flujo.py
```

### 6. Resultado

- 13 pruebas pasan contra PostgreSQL 16 y Python 3.12.
- Se comprobó que fallan si se quita `registrar_evento("logout")` de `LogoutView` (4 fallan) y si el evento se registra antes de validar el refresh (4 fallan).
