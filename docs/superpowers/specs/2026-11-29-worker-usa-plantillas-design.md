# El worker arma el mensaje con las plantillas de correo (cierre de T-10)

**Estado:** diseño aprobado por el responsable (enfoque A).

## Intención

El worker (`notificaciones/worker.py`, `armar_mensaje()`) busca `notificaciones/<plantilla>.txt`, pero casi
ninguna plantilla tiene ese archivo: las de T-08 viven como `.html` en `notificaciones/correo/` y se
renderizan con `preparar_contenido_notificacion()`. Resultado: hoy casi ninguna notificación con plantilla
sale (el `xfail` de `test_alta_usuario_aviso.py` lo documenta).
T-08 pide correos con versión `.txt` y `.html`; T-10 pide que el worker envíe.

## Metas

- El correo sale con texto plano **y** HTML cuando la plantilla está en `PLANTILLAS_CORREO`.
- No se pierde ninguna plantilla que hoy funciona: `2fa_desactivado.txt` y los `prueba.txt` de los tests.
- Pasa el `xfail` de `test_el_worker_entrega_el_aviso_al_usuario_creado` y se quita.

## No metas / anti-metas

- No crear aquí las plantillas de `dispositivo_nuevo` (ST-197, AngelCanelaaa) ni `codigo_cambio_contacto`
  (HU-21). Mientras no existan, esas notificaciones fallan con error visible, como hoy.
- Nunca mandar el contexto en crudo (`{'codigo': ...}`) como cuerpo: puede llevar un código.
- No cambiar la interfaz de los canales (ya aceptan `html`).

## Enfoques considerados

- **A (elegido):** cadena de respaldo en el worker.
- B: solo `preparar_contenido_notificacion()`: `2fa_desactivado` y `codigo_cambio_contacto` saldrían como contexto en crudo.
- C: A + crear las plantillas que faltan: pisa trabajo asignado a otros.

## Diseño

`armar_mensaje(notificacion)` devuelve `(asunto, texto, html)` y prueba, en orden:

1. Mapa de correo (`ALIAS_PLANTILLAS` + `PLANTILLAS_CORREO`) → `renderizar_plantilla_correo()`: asunto, texto y HTML.
2. `notificaciones/<plantilla>.txt` → asunto = `contexto["asunto"]` o `ASUNTO_POR_DEFECTO`, html = `None`.
3. `contexto["texto"]` si existe (misma regla que ya usa `preparar_contenido_notificacion`).
4. Si nada aplica, se propaga `TemplateDoesNotExist`: la notificación sigue el camino de fallo/reintento normal.

`procesar()` pasa el HTML a `canal.enviar(destino, asunto, texto, html)`.

Además: alias `"password_cambiada": "cambio_password"` en `ALIAS_PLANTILLAS` (los llamadores usan el primero).

## Pruebas

- Plantilla del mapa (p. ej. `cuenta_creada`) → el correo sale multipart con HTML.
- `.txt` sin entrada en el mapa (`2fa_desactivado`) → sale solo texto.
- Plantilla inexistente sin `texto` → queda fallida/reintenta y no filtra el contexto.
- `password_cambiada` resuelve a `cambio_password`.
- Se actualizan `test_worker.py`, `test_canal_por_notificacion.py` y `test_desactivar_2fa.py` a la nueva firma; se quita el `xfail`.

## Qué queda al constructor

- Nombre exacto de los helpers y dónde vive la cadena (worker o `services.py`), siempre que `armar_mensaje` siga importable desde `notificaciones.worker`.

## Riesgo

El PR #155 (ST-57) también modifica `worker.py` (`antes_de_enviar`, `tomar_pendientes`, `procesar_lote`). Este cambio solo toca `armar_mensaje` y la llamada en `procesar()`; el conflicto esperado es menor.
