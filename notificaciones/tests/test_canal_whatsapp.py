"""ST-49: pruebas de CanalWhatsApp con httpx falso."""

import httpx
import pytest
from django.test import override_settings

from notificaciones.canales import CanalWhatsApp, ErrorWhatsApp

def _canal(handler):
    cliente = httpx.Client(transport=httpx.MockTransport(handler))
    return CanalWhatsApp(client=cliente)

@override_settings(
    WHATSAPP_ACCESS_TOKEN="token-prueba",
    WHATSAPP_PHONE_NUMBER_ID="123",
    WHATSAPP_API_VERSION="v25.0",
    WHATSAPP_TEMPLATE_NAME="codigo_verificacion",
    WHATSAPP_TEMPLATE_LANG="es_MX",
)
def test_envia_plantilla_codigo_verificacion():
    peticiones = []

    def handler(request):
        peticiones.append(request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.123"}]})

    canal = _canal(handler)
    resultado = canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")

    assert resultado == "wamid.123"
    assert canal.ultimo_id == "wamid.123"
    assert len(peticiones) == 1

@override_settings(
    WHATSAPP_ACCESS_TOKEN="token-prueba",
    WHATSAPP_PHONE_NUMBER_ID="123",
    WHATSAPP_API_VERSION="v25.0",
    WHATSAPP_TEMPLATE_NAME="codigo_verificacion",
    WHATSAPP_TEMPLATE_LANG="es_MX",
)
def test_numero_no_permitido_lanza_error():
    def handler(request):
        return httpx.Response(400, json={"error": {"message": "numero no permitido"}})

    canal = _canal(handler)
    with pytest.raises(ErrorWhatsApp):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")

@override_settings(
    WHATSAPP_ACCESS_TOKEN="token-prueba",
    WHATSAPP_PHONE_NUMBER_ID="123",
    WHATSAPP_API_VERSION="v25.0",
    WHATSAPP_TEMPLATE_NAME="codigo_verificacion",
    WHATSAPP_TEMPLATE_LANG="es_MX",
)
def test_token_vencido_lanza_error():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "token vencido"}})

    canal = _canal(handler)
    with pytest.raises(ErrorWhatsApp):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")
