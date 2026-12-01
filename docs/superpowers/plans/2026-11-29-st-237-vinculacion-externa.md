# ST-237 Vinculación con otro servicio al crear el usuario — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que `POST /api/v1/usuarios/` con `vinculacion {tipo_entidad, entidad_id}` avise al servicio externo dentro de la transacción del alta, y que el alta no se complete si el externo falla.

**Architecture:** módulo nuevo `usuarios/vinculacion.py` con `vincular_entidad()` (cliente `httpx` + traducción de estatus a errores del catálogo); `UsuariosView.post` valida `vinculacion` y lo llama dentro del `transaction.atomic()` del alta, antes de `notificar()`.

**Tech Stack:** Django 5.2, DRF, drf-spectacular, `httpx` (nueva dependencia), pytest con `unittest.mock`.

**Spec:** `docs/superpowers/specs/2026-11-29-st-237-vinculacion-externa-design.md` (contrato: `docs/HU-38/ST-238-contrato-integracion-externa.md`).

## Global Constraints

- `httpx` con timeout (backlog ST-237), versión fija en `requirements.txt`.
- Cuerpo al externo exacto: `{"user_id": "<uuid>", "entidad": {"tipo": "<tipo_entidad>", "id": "<entidad_id>"}}`.
- Settings: `VINCULACION_URL` (vacía = no configurada), `VINCULACION_TIMEOUT` (5 por defecto), `VINCULACION_TOKEN` (vacío = sin cabecera; si existe, `Authorization: Bearer <token>`). El cliente nunca elige URL ni servicio.
- Errores `{codigo, mensaje, campos}`: 404 `entidad_no_encontrada`, 409 `entidad_ya_vinculada`, 400 `datos_invalidos`; timeout, sin conexión, 5xx, cualquier otro estatus no 2xx o `VINCULACION_URL` vacía → 503 `servicio_externo_no_disponible`.
- El token y el cuerpo del externo nunca van a logs ni a la respuesta.
- Sin `vinculacion` (o `null`) el alta se comporta exactamente igual que hoy y no llama al externo.
- Sin migraciones; ruff y `makemigrations --check --dry-run` limpios.
- Tras cambiar `requirements.txt` hay que reconstruir la imagen: `docker compose build api`.

## Review Focus

- El externo responde 2xx distinto de 200 (201, 204) o con cuerpo no JSON: cuenta como éxito, no se lee el cuerpo (Task 1).
- El externo responde 401/403/3xx (autenticación mal configurada): 503, sin filtrar su mensaje (Task 1).
- `vinculacion: null`, `{}`, un texto, o `entidad_id` que no es UUID: 400 sin llamar al externo (Task 2).
- Falla del externo tras guardar el usuario: no quedan `Usuario` ni `Notificacion` (Task 2).
- El token configurado no aparece en la respuesta ni en los logs de un fallo (Task 1).

---

### Task 1: Cliente de vinculación, errores y configuración

**Files:**
- Create: `usuarios/vinculacion.py`
- Create: `usuarios/tests/test_vinculacion.py`
- Modify: `requirements.txt` (agregar `httpx==0.28.1 # t-38/st-237: llamar al servicio externo con timeout`)
- Modify: `config/settings.py` (junto a las demás variables de integración), `.env.example` (las tres variables, comentarios en su propia línea, sin espacios al final)
- Modify: `comun/errores.py` (tres clases), `docs/catalogo-errores.md` (tres filas)

**Interfaces:**
- Consumes: `settings.VINCULACION_URL: str`, `VINCULACION_TIMEOUT: float`, `VINCULACION_TOKEN: str`; `Usuario.id` (UUID).
- Produces:
  - `vincular_entidad(usuario: Usuario, tipo_entidad: str, entidad_id: str | UUID) -> None` en `usuarios/vinculacion.py`; la prueba parchea `usuarios.vinculacion.httpx.post`.
  - En `comun/errores.py`: `EntidadNoEncontrada(exceptions.NotFound)` código `entidad_no_encontrada`; `EntidadYaVinculada(exceptions.APIException)` con `status_code = 409`, código `entidad_ya_vinculada`; `ServicioExternoNoDisponible(exceptions.APIException)` con `status_code = 503`, código `servicio_externo_no_disponible`. Mensajes en español, claros para quien administra.

- [ ] **Step 1: Escribir las pruebas que fallan** en `usuarios/tests/test_vinculacion.py` (sin red: `unittest.mock.patch("usuarios.vinculacion.httpx.post")`, `override_settings` para los tres settings, `UsuarioFactory`). Una función por caso:
  - `test_manda_el_cuerpo_exacto_con_timeout_y_token`: se llama `httpx.post` una vez con `VINCULACION_URL`, `json={"user_id": str(usuario.id), "entidad": {"tipo": "chofer", "id": "<uuid>"}}`, `timeout=VINCULACION_TIMEOUT` y cabecera `Authorization: Bearer <token>`.
  - `test_sin_token_no_manda_authorization`.
  - `test_cualquier_2xx_es_exito` (200, 201, 204, con cuerpo no JSON): no lanza.
  - `test_404_409_400` mapean a `EntidadNoEncontrada`, `EntidadYaVinculada` y `rest_framework.exceptions.ValidationError` (con clave `vinculacion`).
  - `test_503_para_timeout_conexion_5xx_y_otros_estatus`: `httpx.TimeoutException`, `httpx.ConnectError`, 500, 502, 401, 403, 302 → `ServicioExternoNoDisponible`.
  - `test_url_vacia_es_503_y_no_llama_al_externo`.
  - `test_el_token_no_aparece_en_logs_ni_en_el_mensaje_del_error` (usa `caplog` y `str(excinfo.value)` con un token inventado `TOKEN-DE-PRUEBA`).

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `docker compose build api && docker compose run --rm api pytest usuarios/tests/test_vinculacion.py -v`
Expected: FAIL (módulo y errores no existen).

- [ ] **Step 3: Implementar** `vincular_entidad` en `usuarios/vinculacion.py`: si `VINCULACION_URL` está vacía lanza `ServicioExternoNoDisponible` sin llamar; arma cabeceras (solo `Authorization` si hay token); `httpx.post(url, json=..., headers=..., timeout=...)` capturando `httpx.HTTPError` → `ServicioExternoNoDisponible`; traduce el estatus con la tabla de Global Constraints y no lee el cuerpo de la respuesta. Al fallar escribe un `logger.warning` solo con el estatus o el nombre de la excepción. Agregar las tres clases de error, los settings (`env.float` para el timeout), `.env.example` y las filas de `docs/catalogo-errores.md` (misma tabla, con "qué hacer en el cliente").

- [ ] **Step 4: Ejecutar y ver que pasan**

Run: `docker compose run --rm api pytest usuarios/tests/test_vinculacion.py comun/tests/test_env_example.py comun/tests/test_errores.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add requirements.txt config/settings.py .env.example comun/errores.py docs/catalogo-errores.md usuarios/vinculacion.py usuarios/tests/test_vinculacion.py
git commit -m "feat: cliente de vinculación con el servicio externo (ST-237)"
```

### Task 2: Conectar la vinculación al alta de usuarios

**Files:**
- Modify: `usuarios/views_admin.py` (`UsuariosView.post`, `extend_schema`)
- Create: `usuarios/tests/test_alta_vinculacion.py`
- Create: `docs/HU-38/ST-237-llamar-al-otro-servicio.md` (misma estructura que `docs/T-11/ST-57-aplicar-limite-antes-de-enviar.md`: descripción, configuración, cambios, cómo funciona, limitaciones, verificación)

**Interfaces:**
- Consumes: `vincular_entidad(usuario, tipo_entidad, entidad_id) -> None` (Task 1); `VinculacionRequestSerializer` y `AltaUsuarioConVinculacionSchemaSerializer` de `usuarios/openapi_vinculacion.py`; fixtures y `datos_validos` de `usuarios/tests/test_alta_usuario.py` (importar de ahí, patrón de `test_alta_usuario_aviso.py`).
- Produces: `POST /api/v1/usuarios/` acepta `vinculacion` opcional.

- [ ] **Step 1: Escribir las pruebas que fallan** en `test_alta_vinculacion.py` (parchear `usuarios.views_admin.vincular_entidad` donde se prueba el flujo, y `usuarios.vinculacion.httpx.post` en la prueba de extremo a extremo):
  - `test_sin_vinculacion_no_llama_al_externo` y `test_vinculacion_null_es_como_omitirla`.
  - `test_con_vinculacion_valida_responde_201_y_llama_con_usuario_tipo_y_entidad`.
  - `test_si_el_externo_falla_no_queda_usuario_ni_notificacion` (parametrizada con `EntidadNoEncontrada`→404, `EntidadYaVinculada`→409, `ServicioExternoNoDisponible`→503; en cada una `Usuario.objects.filter(email=...)` y `Notificacion.objects` vacíos y el cuerpo trae `codigo`).
  - `test_vinculacion_invalida_responde_400_sin_llamar_al_externo` (parametrizada: `{}`, `"texto"`, `{"tipo_entidad": "", "entidad_id": "<uuid>"}`, `{"tipo_entidad": "chofer", "entidad_id": "no-es-uuid"}`).
  - `test_extremo_a_extremo_con_httpx_simulado`: respuesta 200 simulada → 201 y el cuerpo enviado lleva el `user_id` de la cuenta creada.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `docker compose run --rm api pytest usuarios/tests/test_alta_vinculacion.py -v`
Expected: FAIL.

- [ ] **Step 3: Implementar** en `UsuariosView.post`: tras `serializer.is_valid(raise_exception=True)`, si `request.data.get("vinculacion")` no es `None`, validarlo con `VinculacionRequestSerializer(data=...)` (`raise_exception=True`) antes de crear nada; dentro del `transaction.atomic()` existente, después de `serializer.save(...)` y antes de `notificar(...)`, llamar `vincular_entidad(usuario, datos["tipo_entidad"], datos["entidad_id"])`. Cambiar `extend_schema(request=...)` del POST a `AltaUsuarioConVinculacionSchemaSerializer` y agregar a `responses` los 400, 404, 409 y 503 con `ErrorVinculacionSerializer`. Escribir la doc de ST-237 (incluye la limitación de la vinculación huérfana y los settings por confirmar con gomez-d).

- [ ] **Step 4: Verificación completa**

Run:
```bash
docker compose run --rm api ruff check .
docker compose run --rm api python manage.py makemigrations --check --dry-run
docker compose run --rm api pytest
```
Expected: ruff sin hallazgos, sin migraciones pendientes, toda la suite en verde (mismos `xfail` que antes de este trabajo).

- [ ] **Step 5: Commit**

```bash
git add usuarios/views_admin.py usuarios/tests/test_alta_vinculacion.py docs/HU-38/ST-237-llamar-al-otro-servicio.md
git commit -m "feat: el alta de usuarios vincula la cuenta con el servicio externo (ST-237)"
```
