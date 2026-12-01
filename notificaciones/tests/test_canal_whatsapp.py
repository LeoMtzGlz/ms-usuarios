"""ST-49: pruebas de CanalWhatsApp con httpx falso."""

import json

import httpx
import pytest
from django.test import override_settings

from notificaciones.canales import CanalWhatsApp, ErrorWhatsApp

BASE = dict(
    WHATSAPP_ACCESS_TOKEN="token-prueba",
    WHATSAPP_PHONE_NUMBER_ID="123",
    WHATSAPP_API_VERSION="v25.0",
    WHATSAPP_TEMPLATE_NAME="codigo_verificacion",
    WHATSAPP_TEMPLATE_LANG="es_MX",
)

def _canal(handler):
    cliente = httpx.Client(transport=httpx.MockTransport(handler))
    return CanalWhatsApp(client=cliente)

@override_settings(**BASE)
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
    payload = json.loads(peticiones[0].content)
    assert payload["messaging_product"] == "whatsapp"
    assert payload["to"] == "524431112233"
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "codigo_verificacion"
    assert payload["template"]["language"]["code"] == "es_MX"
    assert "123456" in str(payload)

@override_settings(**BASE)
def test_numero_no_permitido_lanza_error():
    def handler(request):
        return httpx.Response(400, json={"error": {"message": "numero no permitido"}})

    canal = _canal(handler)
    with pytest.raises(ErrorWhatsApp):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")

@override_settings(**BASE)
def test_token_vencido_lanza_error():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "token vencido"}})

    canal = _canal(handler)
    with pytest.raises(ErrorWhatsApp):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")

@override_settings(**BASE)
def test_200_sin_messages_lanza_error():
    def handler(request):
        return httpx.Response(200, json={})

    canal = _canal(handler)
    with pytest.raises(ErrorWhatsApp):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")

@override_settings(**BASE)
def test_sin_codigo_lanza_value_error():
    def handler(request):
        return httpx.Response(200, json={"messages": [{"id": "wamid.123"}]})

    canal = _canal(handler)
    with pytest.raises(ValueError):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo=None)

@override_settings(**{**BASE, "WHATSAPP_ACCESS_TOKEN": ""})
def test_sin_token_no_llama_a_meta():
    peticiones = []

    def handler(request):
        peticiones.append(request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.123"}]})

    canal = _canal(handler)
    with pytest.raises(ValueError):
        canal.enviar("+524431112233", "Tu codigo", "Tu codigo es 123456", codigo="123456")
    assert peticiones == []
