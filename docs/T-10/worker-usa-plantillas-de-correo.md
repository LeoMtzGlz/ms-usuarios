# T-10 — El worker envía las plantillas de correo (HTML)

### 1. Descripción

Antes, `procesar()` descartaba el HTML y enviaba solo texto. Ahora `armar_mensaje()` devuelve
`(asunto, texto, html)` y `procesar()` llama `canal.enviar(destino, asunto, texto, html)`.
Los canales no cambiaron (`html=None` ya era válido). Nunca se manda el `contexto` crudo como cuerpo
(lleva códigos).

### 2. Cadena de respaldo de `armar_mensaje`

1. Plantilla de correo del mapa `PLANTILLAS_CORREO` (con alias) -> asunto, texto y html.
2. `notificaciones/<plantilla>.txt` -> html `None`.
3. `contexto["texto"]` -> html `None`.
4. Si nada aplica, se propaga `TemplateDoesNotExist` y la notificación queda fallida.

### 3. Alias

`password_cambiada` es alias de `cambio_password` (`ALIAS_PLANTILLAS`): ambos nombres usan la misma plantilla.

### 4. Cambios

| Archivo | Cambio |
|---|---|
| `notificaciones/worker.py` | `procesar()` pasa el html al canal. |
| `notificaciones/tests/test_worker.py` | `CanalFalso` acepta html; prueba nueva `test_el_worker_pasa_el_html_al_canal`. |
| `usuarios/tests/test_alta_usuario_aviso.py` | Se cierra el xfail de entrega real. |

### 5. Pendientes

- **ST-197** (AngelCanelaaa): plantilla `dispositivo_nuevo`; mientras no exista cae al respaldo `.txt` / `contexto["texto"]`.
- **HU-21**: plantilla `codigo_cambio_contacto`; mismo respaldo mientras no exista.
