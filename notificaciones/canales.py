import logging
import re
from abc import ABC, abstractmethod

import httpx
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger("svc.notificaciones")

class Canal(ABC):
    """Clase base para todos los canales de notificación."""

    @abstractmethod
    def enviar(self, destino: str, asunto: str, texto: str, html: str | None = None) -> None:
        """Envía el mensaje al destino indicado."""
        pass

class CanalConsola(Canal):
    """Canal para desarrollo: imprime el mensaje en la consola."""

    def enviar(self, destino: str, asunto: str, texto: str, html: str | None = None) -> None:
        logger.info("--- MENSAJE A CONSOLA ---")
        logger.info("Para: %s", destino)
        logger.info("Asunto: %s", asunto)
        logger.info("Mensaje: %s", texto)
        logger.info("-------------------------")

# T-08/ST-41: Crear la clase CanalCorreo para enviar notificaciones por correo electrónico
class CanalCorreo(Canal):
    """Canal para enviar notificaciones por correo electrónico."""

    def enviar(self, destino: str, asunto: str, texto: str, html: str | None = None) -> None:
        mensaje = EmailMultiAlternatives(
            subject=asunto,
            body=texto,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[destino],
        )

        # T-08/ST-42: Adjuntar versión HTML cuando se proporciona
        if html:
            mensaje.attach_alternative(html, "text/html")

        mensaje.send(fail_silently=False)

        logger.info("Correo enviado correctamente a: %s", destino)

# t-09/st-48: Canal de WhatsApp con la Cloud API de 【entity-Meta¦canonical_name=Meta】
class ErrorWhatsApp(Exception):
    """【entity-Meta¦canonical_name=Meta】 respondió con error. El mensaje trae su código y texto, nunca el token."""

class CanalWhatsApp(Canal):
    """Envía el código de 6 dígitos con una plantilla de 【entity-Meta¦canonical_name=Meta】."""

    def __init__(self, client: httpx.Client | None = None):
        self._client = client
        self.ultimo_id: str | None = None

    def _url(self) -> str:
        return (
            f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}"
            f"/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        )

    def _payload(self, destino: str, texto: str) -> dict:
        # Si el texto es exactamente hello_world, manda la plantilla de prueba
        # sin importar lo que diga WHATSAPP_TEMPLATE_NAME en settings.
        if texto.strip() == "hello_world":
            return {
                "messaging_product": "whatsapp",
                "to": destino.lstrip("+"),
                "type": "template",
                "template": {"name": "hello_world", "language": {"code": "en_US"}},
            }

        plantilla = settings.WHATSAPP_TEMPLATE_NAME
        payload = {
            "messaging_product": "whatsapp",
            "to": destino.lstrip("+"),
            "type": "template",
        }
        if plantilla == "hello_world":  # plantilla de prueba de Meta, sin parámetros
            payload["template"] = {"name": plantilla, "language": {"code": "en_US"}}
            return payload

        coincidencia = re.search(r"\b\d{6}\b", texto)
        if not coincidencia:
            raise ValueError("No se encontró el código de 6 dígitos en el mensaje")
        codigo = coincidencia.group()
        payload["template"] = {
            "name": plantilla,
            "language": {"code": settings.WHATSAPP_TEMPLATE_LANG},
            "components": [
                {"type": "body", "parameters": [{"type": "text", "text": codigo}]},
                {"type": "button", "sub_type": "url", "index": "0",
                 "parameters": [{"type": "text", "text": codigo}]},
            ],
        }
        return payload

    def enviar(self, destino: str, asunto: str, texto: str, html: str | None = None) -> str | None:
        if not settings.WHATSAPP_ACCESS_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
            raise ValueError("Faltan WHATSAPP_ACCESS_TOKEN o WHATSAPP_PHONE_NUMBER_ID")

        payload = self._payload(destino, texto)
        headers = {"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}

        if self._client is not None:
            respuesta = self._client.post(self._url(), json=payload, headers=headers, timeout=10)
        else:
            with httpx.Client(timeout=10) as cliente:
                respuesta = cliente.post(self._url(), json=payload, headers=headers)

        if respuesta.status_code >= 400:
            try:
                error = respuesta.json().get("error", {})
            except ValueError:
                error = {}
            raise ErrorWhatsApp(
                f"Meta {respuesta.status_code} (código {error.get('code')}): {error.get('message')}"
            )

        self.ultimo_id = respuesta.json()["messages"][0]["id"]
        logger.info("WhatsApp enviado a %s (id de Meta: %s)", destino, self.ultimo_id)
        return self.ultimo_id