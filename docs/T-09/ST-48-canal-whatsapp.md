Estado: En revisión
Responsable: Diego Lomeli

# ST-48 - Canal de WhatsApp con la Cloud API de Meta

## Qué se hizo


## Qué se hizo
Se creó `CanalWhatsApp` en `notificaciones/canales.py` para enviar el código de verificación de 6 dígitos con una plantilla de Meta.

- Usa `httpx` con `https://graph.facebook.com/{WHATSAPP_API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages`
- Usa `Authorization: Bearer WHATSAPP_ACCESS_TOKEN` (el token nunca se guarda en logs ni en errores)
- El worker le pasa el código directo: `canal.enviar(destino, asunto, texto, codigo=codigo)`
- El canal **ya no busca el código con regex en el texto**

## Configuración
En `.env` (local, nunca se sube a GitHub):

WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_BUSINESS_ACCOUNT_ID=
WHATSAPP_API_VERSION=v25.0
WHATSAPP_TEMPLATE_NAME=codigo_verificacion
WHATSAPP_TEMPLATE_LANG=es_MX

## Plantilla
La plantilla se decide por `settings.WHATSAPP_TEMPLATE_NAME`, no por el texto.
- Producción: `codigo_verificacion` (`es_MX`, tipo `Authentication`, botón `Copiar código`, vigencia 10 minutos)
- Prueba: `WHATSAPP_TEMPLATE_NAME=hello_world` (`en_US`, sin código)

Si falta el código, lanza `ValueError`. Si Meta responde error, lanza `ErrorWhatsApp` sin el token.

## Respaldo por correo mientras Meta bloquea `codigo_verificacion`
**Estado actual:** Meta no permite crear la plantilla `codigo_verificacion` en esta cuenta de WhatsApp Business. Por eso, hoy los envíos por WhatsApp con esa plantilla fallan.

**Qué pasa cuando falla:**
1. El worker intenta enviar por WhatsApp.
2. Si falla, queda pendiente y se reintenta.
3. Después de 3 intentos fallidos, el worker crea una copia por correo con la misma plantilla y contexto.
4. La notificación original por WhatsApp se marca como fallida, sin dejar el código en el contexto ni en el error.

## Pruebas
- `ruff check .`: `All checks passed!`
- `pytest notificaciones/tests/test_canal_por_notificacion.py notificaciones/tests/test_worker.py -q`: `18 passed`