# ST-47 - Plantilla codigo_verificacion

## Datos de la plantilla que se intentó crear
- Nombre: codigo_verificacion
- Idioma: es_MX (Español - México)
- Categoría: Authentication
- Botón: Copiar código / Copy code
- Validez: 10 minutos

## Estado en Meta: BLOQUEADA - No se pudo crear

Se intentó crear la plantilla paso a paso manual en Administrador de WhatsApp > Crear plantilla > Autenticación, sin usar links de IA.

Meta responde:
> "Esta cuenta de WhatsApp Business no tiene permiso para crear una plantilla de mensaje"

### Causa
- La cuenta es de prueba (Test Messaging Account)
- No tiene empresa verificada
- No tiene método de pago registrado. 【entity-Meta¦canonical_name=Meta】 pide tarjeta para plantillas de Autenticación.

Se intentó con usuario invitado y con el dueño de la cuenta, en ambos casos da el mismo error. No es un problema de permisos del usuario, es de la cuenta (WABA).

## Prueba con hello_world
- Se hizo prueba con hello_world en ST-48 y sí llegó el mensaje "Welcome and congratulations!!" a WhatsApp, con wamid de 【entity-Meta¦canonical_name=Meta】.
- Esto demuestra que el canal sí funciona, solo falta que la WABA tenga permiso para crear la plantilla de autenticación.

## Evidencia
- Captura del error de Meta adjunta en el PR #153: "Esta cuenta de WhatsApp Business no tiene permiso para crear una plantilla de mensaje"

## Sin secretos
- No se suben tokens, ni Phone Number ID, ni WABA ID