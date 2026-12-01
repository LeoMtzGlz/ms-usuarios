# HU-32 / ST-214 · Claim `mfa` para permisos de administrador

## Objetivo

Evitar que un token que no pasó por el segundo factor pueda utilizar permisos de
administrador, aunque incluya el rol `administrador`.

## Cambios

- Los JWT emitidos después de verificar el código 2FA incluyen `mfa: true` tanto
  en el token de acceso como en el de renovación.
- El login normal no agrega el claim `mfa`.
- `EsAdministrador` exige al mismo tiempo el rol `administrador` y `mfa: true`.
- Un administrador sin el claim recibe `403 requiere_configurar_2fa`.
- Un usuario de otro rol conserva la respuesta general `403 sin_permiso`.
- Al renovar una sesión que ya completó el segundo factor, el nuevo token de
  acceso conserva el claim.

## Archivos

| Archivo | Cambio |
| --- | --- |
| `usuarios/tokens.py` | Agrega `mfa: true` al flujo que emite JWT después del 2FA |
| `comun/permisos.py` | Refuerza `EsAdministrador` |
| `comun/permisos.py` | Devuelve el error `requiere_configurar_2fa` cuando falta el claim |
| `usuarios/tests/test_claim_mfa.py` | Pruebas del claim, el permiso y la renovación |

## Pruebas

```bash
docker compose run --rm api pytest usuarios/tests/test_claim_mfa.py
```

No se agregaron modelos ni migraciones.
