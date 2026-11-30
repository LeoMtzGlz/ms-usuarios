# ST-48 - CanalWhatsApp

## Qué se hizo
- `CanalWhatsApp` en `notificaciones/canales.py` con `httpx`
- Usa Graph API `v25.0`
- Si `texto == "hello_world"`, manda plantilla `hello_world` en `en_US`
- Si no, manda plantilla `codigo_verificacion` con código de 6 dígitos
- Si no hay token o Phone Number ID, lanza `ValueError`
- Si Meta responde error, lanza `ErrorWhatsApp` sin mostrar el token
- `settings.py` lee las 3 variables de WhatsApp con `default=""`
- `requirements.txt` incluye `httpx==0.29.0`

## Prueba real
- Se envió `hello_world` a número de prueba
- Meta respondió `wamid...` y llegó mensaje "Welcome and congratulations!!"

## Sin secretos
- No se suben tokens, ni Phone Number ID, ni WABA ID