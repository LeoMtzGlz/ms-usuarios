# ST-165 - Pruebas de aceptación de HU-21 (consultar y editar mi perfil)

Archivo: `usuarios/tests/test_perfil_aceptacion.py`. Usa solo la API pública
(`GET`/`PATCH /api/v1/auth/perfil/` y `POST /api/v1/auth/perfil/contacto/solicitar|confirmar/`).

## Casos cubiertos

**Edición correcta**
- `PATCH` cambia nombre, apellidos y canal preferido, y `GET` muestra los datos nuevos sin tocar el contacto.
- El correo o el teléfono nuevo se guarda (normalizado y marcado como verificado) solo al confirmar el código.

**Dato duplicado**
- Un correo (sin importar mayúsculas) o teléfono (sin importar el formato) de otra cuenta se rechaza al solicitar, sin generar código ni notificación.
- Si otra cuenta ocupa el dato entre la solicitud y la confirmación, la confirmación también se rechaza.

**El contacto no cambia sin código**
- Solicitar el cambio no modifica el contacto.
- Un código incorrecto, o un código emitido para otro contacto, no lo modifica.
- `PATCH /perfil/` con `correo`, `email` o `telefono` responde 400: no hay forma de saltarse el código.

## Ejecución

```bash
docker compose run --rm api pytest usuarios/tests/test_perfil_aceptacion.py -v
```

El detalle técnico de ST-163 y ST-164 (expiración, intentos, límite de solicitudes, worker) sigue en
`usuarios/tests/test_perfil.py` y `usuarios/tests/test_cambio_contacto.py`.
