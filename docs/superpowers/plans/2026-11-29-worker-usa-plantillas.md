# El worker arma el mensaje con las plantillas de correo — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** que `armar_mensaje()` del worker use las plantillas de correo (texto + HTML) y conserve el respaldo `.txt`, para que las notificaciones con plantilla se entreguen.

**Architecture:** `armar_mensaje()` devuelve `(asunto, texto, html)` y prueba en orden: mapa de correo → `.txt` → `contexto["texto"]` → `TemplateDoesNotExist`. `procesar()` pasa el HTML a `canal.enviar()`.

**Tech Stack:** Django, pytest, Docker Compose (`docker compose run --rm api pytest`).

**Spec:** `docs/superpowers/specs/2026-11-29-worker-usa-plantillas-design.md`

## Global Constraints

- Nunca mandar el contexto en crudo como cuerpo del mensaje.
- No cambiar la interfaz de los canales (`enviar(destino, asunto, texto, html=None)` ya existe).
- No crear plantillas de `dispositivo_nuevo` ni `codigo_cambio_contacto`.
- `armar_mensaje` debe seguir importable desde `notificaciones.worker`.
- `ruff check .` y `makemigrations --check --dry-run` deben seguir limpios; sin migraciones nuevas.

## Review Focus

- `contexto` vacío o `None` con plantilla del mapa: no truena por el contexto (`renderizar_plantilla_correo` ya usa `contexto or {}`).
- Plantilla desconocida con `contexto["texto"]` vacío o ausente: falla y no filtra el código (Task 1).
- Plantilla con alias (`codigo_activacion`, `password_cambiada`) resuelve igual que su nombre real (Task 1).
- Un `.txt` que cae al respaldo sin `contexto["asunto"]` usa `ASUNTO_POR_DEFECTO` (Task 1).
- Canal que solo acepta 3 argumentos (los falsos de los tests) no se rompe: se actualizan en Task 2.

---

### Task 1: Cadena de respaldo en `armar_mensaje` y alias

**Files:**
- Modify: `notificaciones/worker.py:74-84` (`armar_mensaje`)
- Modify: `notificaciones/plantillas.py` (`ALIAS_PLANTILLAS`)
- Modify: `usuarios/tests/test_desactivar_2fa.py:92` (desempaquetar 3 valores)
- Test: `notificaciones/tests/test_armar_mensaje.py` (nuevo)

**Interfaces:**
- Consumes: `renderizar_plantilla_correo(nombre, contexto) -> (asunto, texto, html)`, `ALIAS_PLANTILLAS`, `PLANTILLAS_CORREO` (de `notificaciones.plantillas`); `ASUNTO_POR_DEFECTO` (ya en `worker.py`).
- Produces: `armar_mensaje(notificacion: Notificacion) -> tuple[str, str, str | None]`.

- [ ] **Step 1: Escribir las pruebas que fallan** en `notificaciones/tests/test_armar_mensaje.py`. Usar `Notificacion(plantilla=..., contexto=...)` sin guardar (no necesita BD) y, para el `.txt`, el mismo loader `locmem` de `test_worker.py`:
  - `test_plantilla_del_mapa_devuelve_texto_y_html`: `cuenta_creada` con un contexto válido → `html` contiene `<html` (o la etiqueta que use `base.html`) y `texto` no es vacío.
  - `test_alias_password_cambiada_usa_cambio_password`: `armar_mensaje(password_cambiada)` == `armar_mensaje(cambio_password)` con el mismo contexto.
  - `test_txt_sin_entrada_en_el_mapa_devuelve_html_none`: `2fa_desactivado` con `{"nombre": "Ana", "fecha": "hoy", "asunto": "Se desactivó la verificación en dos pasos"}` → asunto igual al del contexto, `"Hola Ana" in texto`, `html is None`.
  - `test_txt_sin_asunto_usa_el_asunto_por_defecto`: plantilla `prueba` (locmem) sin `asunto` → `asunto == worker.ASUNTO_POR_DEFECTO`.
  - `test_respaldo_usa_contexto_texto`: plantilla `inexistente` con `{"texto": "Hola"}` → `("Aviso de tu cuenta", "Hola", None)`.
  - `test_sin_plantilla_ni_texto_falla_sin_filtrar_el_codigo`: plantilla `inexistente` con `{"codigo": "123456"}` → `pytest.raises(TemplateDoesNotExist)` y `"123456" not in str(excinfo.value)`.

- [ ] **Step 2: Ejecutar y ver que fallan**

Run: `docker compose run --rm api pytest notificaciones/tests/test_armar_mensaje.py -v`
Expected: FAIL (hoy devuelve 2 valores y no conoce el mapa ni el alias).

- [ ] **Step 3: Implementar** `armar_mensaje(notificacion) -> tuple[str, str, str | None]` en `worker.py` con la cadena del diseño: (1) si `ALIAS_PLANTILLAS.get(plantilla, plantilla)` está en `PLANTILLAS_CORREO`, devolver `renderizar_plantilla_correo(...)`; (2) `try render_to_string(f"notificaciones/{plantilla}.txt", contexto)` → `(contexto.get("asunto") or ASUNTO_POR_DEFECTO, texto.strip(), None)`; (3) `except TemplateDoesNotExist`: si `contexto.get("texto")` devolver `(asunto, contexto["texto"], None)`, si no relanzar. Agregar `"password_cambiada": "cambio_password"` a `ALIAS_PLANTILLAS`. Actualizar el docstring (ya no dice "mientras no existan"). Importar de `notificaciones.plantillas` y `django.template.TemplateDoesNotExist`.

- [ ] **Step 4: Ajustar** `test_el_aviso_se_puede_armar_y_no_lleva_datos_secretos` a `asunto, texto, _html = armar_mensaje(aviso)`.

- [ ] **Step 5: Ejecutar y ver que pasan**

Run: `docker compose run --rm api pytest notificaciones/tests/test_armar_mensaje.py usuarios/tests/test_desactivar_2fa.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add notificaciones/worker.py notificaciones/plantillas.py notificaciones/tests/test_armar_mensaje.py usuarios/tests/test_desactivar_2fa.py
git commit -m "fix: armar_mensaje usa las plantillas de correo con respaldo a .txt"
```

### Task 2: El worker envía el HTML y se cierra el xfail

**Files:**
- Modify: `notificaciones/worker.py` (`procesar`, línea de `armar_mensaje` y `canal.enviar`)
- Modify: `notificaciones/tests/test_worker.py` (`CanalFalso.enviar`)
- Modify: `notificaciones/tests/test_canal_por_notificacion.py` (si define un canal falso de 3 argumentos)
- Modify: `usuarios/tests/test_alta_usuario_aviso.py:162-175` (quitar el `@pytest.mark.xfail` y su comentario)
- Test: `notificaciones/tests/test_worker.py` (una prueba nueva)

**Interfaces:**
- Consumes: `armar_mensaje(...) -> (asunto, texto, html)` (Task 1); `Canal.enviar(destino, asunto, texto, html=None)`.
- Produces: `procesar()` llama `canal.enviar(destino_de(notificacion), asunto, texto, html)`.

- [ ] **Step 1: Escribir la prueba que falla** en `test_worker.py`: `test_el_worker_pasa_el_html_al_canal` con una notificación `cuenta_creada` y un `CanalFalso` que guarda `(destino, asunto, texto, html)`; afirmar que `html` no es `None` y que `texto` no contiene `<`. Actualizar `CanalFalso.enviar(self, destino, asunto, texto, html=None)` y su lista `enviados` para guardar el html; ajustar las aserciones existentes que comparan tuplas de 3 elementos.

- [ ] **Step 2: Ejecutar y ver que falla**

Run: `docker compose run --rm api pytest notificaciones/tests/test_worker.py -v`
Expected: FAIL (el worker no pasa el HTML).

- [ ] **Step 3: Implementar** en `procesar()`: `asunto, texto, html = armar_mensaje(notificacion)` y `canal.enviar(destino_de(notificacion), asunto, texto, html)`.

- [ ] **Step 4: Quitar el `xfail`** de `test_el_worker_entrega_el_aviso_al_usuario_creado` (y el comentario de sección "pendiente fuera de esta subtarea" si queda sin sentido). Revisar `test_canal_por_notificacion.py` por canales falsos de 3 argumentos y ajustarlos igual.

- [ ] **Step 5: Verificación completa**

Run:
```bash
docker compose run --rm api ruff check .
docker compose run --rm api python manage.py makemigrations --check --dry-run
docker compose run --rm api pytest
```
Expected: ruff sin hallazgos, sin migraciones pendientes, todo en verde. Hay un `xfail` menos que antes (el de `test_alta_usuario_aviso.py` ya pasa).

- [ ] **Step 6: Documentar** en `docs/T-10/` (misma convención que `docs/T-11/ST-57-...md`): cadena de respaldo, alias y pendientes de ST-197 y HU-21.

- [ ] **Step 7: Commit**

```bash
git add notificaciones usuarios docs
git commit -m "fix: el worker envía el HTML de las plantillas de correo y se quita el xfail"
```
