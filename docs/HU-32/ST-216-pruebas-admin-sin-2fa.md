# HU-32 / ST-216 · Pruebas: administrador sin 2FA no accede a endpoints de admin

**Subtarea:** ID 216 · [Pruebas] Pruebas
**Historia:** HU-32 · Exigir 2FA a los administradores
**Responsable:** Isamar Chávez Díaz (chamar29) · **Revisa:** Isis Vázquez (isis0015)
**Rama:** `t-32/st-216`
**Depende de:** ST-214 (claim `mfa` en `EsAdministrador`) y ST-215 (desactivar 2FA)
**Estado:** En revisión

## Objetivo

Comprobar con pruebas de aceptación el criterio de HU-32: **un administrador sin segundo
factor no accede a los endpoints de administrador**. Las pruebas usan solo la API pública
(`login`, `2fa/activar`, `2fa/confirmar`, `2fa/verificar`), sin fabricar tokens a mano, para
probar el flujo real que vivirá un administrador.

## Qué cambió

| Archivo | Cambio |
| --- | --- |
| `usuarios/tests/test_hu32_aceptacion.py` | 8 pruebas de aceptación de HU-32 |
| `docs/HU-32/ST-216-pruebas-admin-sin-2fa.md` | Este documento |

No cambia código de la aplicación, modelos ni migraciones.

## Casos cubiertos

| # | Caso | Resultado esperado |
| --- | --- | --- |
| 1 | Admin **sin 2FA** inicia sesión y entra a `GET/POST /api/v1/usuarios/` y `GET /api/v1/auditoria/` | 403 `requiere_configurar_2fa` en los tres |
| 2 | Admin sin 2FA intenta cambiar el rol o desactivar a otro usuario | 403 y el otro usuario no cambia |
| 3 | Admin sin 2FA entra a su perfil y a `2fa/activar/` | 200: el bloqueo es solo para lo administrativo, así puede configurarlo |
| 4 | Admin que **activa** el 2FA pero sigue con su token anterior (sin pasar por `2fa/verificar`) | 403 `requiere_configurar_2fa`: configurar no basta, hay que verificar |
| 5 | Admin activa y confirma el 2FA, vuelve a iniciar sesión, verifica el código | El login pide `token_temporal` y con el token verificado entra (200) a usuarios y auditoría |
| 6 | Admin con sesión verificada intenta **desactivar** su 2FA (ST-215) | 403 `admin_requiere_2fa` y sigue siendo admin |
| 7–8 | Cliente y operativo con 2FA verificado intentan entrar a `/api/v1/usuarios/` | 403 `sin_permiso` (el claim `mfa` no da permisos de admin) |

## Las pruebas detectan fallas reales

Se cambió el código a propósito para comprobar que las pruebas fallan:

| Cambio hecho a propósito | Pruebas que fallan |
| --- | --- |
| Quitar la revisión del claim `mfa` en `EsAdministrador` (ST-214) | 1, 2 y 4 |
| Permitir que un administrador desactive su 2FA (ST-215) | 6 |

## Detalle técnico

Al confirmar el 2FA se guarda el intervalo del código usado (`ultimo_intervalo`) y ese código
ya no sirve para iniciar sesión. Por eso, para verificar el login, las pruebas usan el código
del **siguiente** intervalo de 30 s, que el servidor acepta (`valid_window=1`).

## Cómo probarlo

```powershell
$env:SECRET_KEY = "clave-de-prueba"
$env:DATABASE_URL = "sqlite:///prueba.db"
python -m pytest usuarios/tests/test_hu32_aceptacion.py -v
Remove-Item prueba.db
```

Resultado: `8 passed`.

## Checklist

- [x] `python -m ruff check .` sin errores
- [x] `python manage.py makemigrations --check --dry-run` → No changes detected
- [x] `python -m pytest` (solo fallan las pruebas de PostgreSQL que también fallan en development con SQLite)
- [x] Sin `.env`, llaves ni `prueba.db` en el commit