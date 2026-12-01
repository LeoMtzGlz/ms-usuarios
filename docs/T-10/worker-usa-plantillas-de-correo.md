# T-10 — El worker envía las plantillas de correo (HTML)

### 1. Descripción

Antes de esta rama, `armar_mensaje()` solo buscaba `notificaciones/<plantilla>.txt`: las notificaciones
con plantilla del mapa de correo fallaban con `TemplateDoesNotExist`. Ahora `armar_mensaje()` devuelve
`(asunto, texto, html)` y `procesar()` llama `canal.enviar(destino, asunto, texto, html)`.
Los canales no cambiaron (`html=None` ya era válido). Nunca se manda el `contexto` crudo como cuerpo
(lleva códigos).

### 2. Cadena de respaldo de `armar_mensaje`

1. Plantilla de correo del mapa `PLANTILLAS_CORREO` (con alias) -> asunto, texto y html.
2. `notificaciones/<plantilla>.txt` -> html `None`.
3. `contexto["texto"]` -> html `None`.
4. Si nada aplica, se propaga `TemplateDoesNotExist` y la notificación queda fallida.

### 3. Alias

`ALIAS_PLANTILLAS` (`notificaciones/plantillas.py`) mapea `codigo_activacion` -> `activacion`,
`codigo_recuperacion` -> `recuperacion_password` y `password_cambiada` -> `cambio_password`: ambos nombres
de cada par usan la misma plantilla.

### 4. Cambios

| Archivo | Cambio |
|---|---|
| `notificaciones/worker.py` | `armar_mensaje()` con la cadena de respaldo y `procesar()` pasa el html al canal. |
| `notificaciones/plantillas.py` | Alias `password_cambiada` -> `cambio_password`. |
| `notificaciones/templates/notificaciones/correo/activacion.html` | Usa la clave `minutos` que pasa `usuarios/codigos.py` (antes `minutos_expiracion`, mostraba siempre 15). |
| `notificaciones/tests/test_armar_mensaje.py` | Pruebas de la cadena de respaldo, de los alias y de los minutos de activación. |
| `usuarios/tests/test_desactivar_2fa.py` | Ajuste de la prueba al nuevo flujo. |
| `notificaciones/tests/test_worker.py` | `CanalFalso` acepta html; prueba nueva `test_el_worker_pasa_el_html_al_canal`. |
| `usuarios/tests/test_alta_usuario_aviso.py` | Se cierra el xfail de entrega real. |

### 5. Pendientes

- **ST-197** (AngelCanelaaa): plantilla `dispositivo_nuevo`; mientras no exista, `armar_mensaje` falla con `TemplateDoesNotExist` (su llamador, `usuarios/tokens.py`, no pasa `texto`), se reintenta 3 veces y queda `fallida`. Es el fallo visible buscado.
- **HU-21**: plantilla `codigo_cambio_contacto`; mismo comportamiento mientras no exista (`usuarios/codigos.py` tampoco pasa `texto`).

### 6. Nota operativa

Con `CANAL_NOTIFICACIONES=consola` (el valor por defecto) `CanalConsola` registra el texto del mensaje en
INFO, así que los códigos aparecen en el log de `svc.notificaciones`. En producción debe usarse
`CANAL_NOTIFICACIONES=correo`.
