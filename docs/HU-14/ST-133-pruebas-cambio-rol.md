# ST-133 · Pruebas de cambio de rol de usuario

- **Historia de usuario:** HU-14 · Cambiar el rol de un usuario
- **Rama:** `t-14/st-133`
- **Responsable:** Daniel Orlando Ceja Olloqui (`l22420448@jiquilpan.tecnm.mx`)

## Objetivo

Validar mediante pruebas automatizadas el comportamiento integral del endpoint `PATCH /api/v1/usuarios/{id}/rol/` y su registro en la bitácora de auditoría.

## Cobertura de pruebas (`usuarios/tests/test_cambiar_rol.py`)

- **Cambio de rol exitoso:** un administrador puede asignar cualquiera de los roles válidos (`administrador`, `cliente`, `operativo`), persistiendo el cambio en base de datos (`200 OK`).
- **Revocación inmediata de sesión:** al degradar o modificar un rol se incrementa `token_version`.
- **Auditoría en bitácora:** se genera un registro `rol_cambiado` con el administrador ejecutor, `usuario_id`, `rol_anterior` y `rol_nuevo`, evitando eventos duplicados si el rol no cambia.
- **Protección contra auto-modificación:** un administrador recibe `400 Bad Request` si intenta quitarse o cambiar su propio rol.
- **Control de acceso:** usuarios con rol `cliente` u `operativo` son rechazados con `403 Forbidden`, y peticiones sin autenticación responden `401 Unauthorized`.
- **Validaciones y rutas:** roles inexistentes responden `400 Bad Request`, usuarios inexistentes `404 Not Found` y métodos distintos a `PATCH` responden `405 Method Not Allowed`.

## Verificación

- `ruff check .` sin advertencias ni errores.
- `pytest usuarios/tests/test_cambiar_rol.py` y suite completa en verde.
