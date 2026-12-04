# ST-160 - Prueba de desbloqueo (HU-20)

**Estado:** Completada
**Responsable:** Téllez Olloqui José de Jesús (21420234)
**Revisa:** López Rivas Estefanía (estefanialr123)

Archivo: `usuarios/tests/test_desbloqueo_login.py`. Comprueba el criterio de la subtarea:
**después de desbloquear, el usuario puede entrar**. Usa el login real (`POST /api/v1/auth/login/`)
con django-axes encendido y el endpoint de ST-159 (`POST /api/v1/usuarios/{id}/desbloquear/`).

## Casos cubiertos

**Entra después de desbloquear**
- Con su correo, y el token que recibe sirve para consultar `GET /api/v1/auth/perfil/`.
- Con su teléfono.
- Aunque escriba el correo con mayúsculas.
- Desde todas las IP donde quedó bloqueado (Axes bloquea por usuario + IP).

**El desbloqueo reinicia el contador**
- Vuelve a tener sus 5 intentos: 4 fallos no lo bloquean y luego entra.
- Si vuelve a fallar 5 veces, se bloquea otra vez (la protección sigue activa).

**Sin desbloqueo no entra**
- Desbloquear otra cuenta no lo deja entrar a él.
- Si quien intenta desbloquear no es administrador (cliente u operativo), recibe 403 y la cuenta sigue bloqueada.

## Ejecución

```bash
docker compose run --rm api pytest usuarios/tests/test_desbloqueo_login.py -v
```

El contrato del endpoint (respuesta, bitácora, permisos) está en `usuarios/tests/test_desbloquear_usuario.py` (ST-159).
