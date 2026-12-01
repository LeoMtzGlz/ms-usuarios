"""ST-212: pruebas de aceptación del inicio de sesión con segundo factor."""

import time

import pyotp
import pytest
from cryptography.fernet import Fernet
from django.core import signing

from comun.cifrado import cifrar
from usuarios.dos_factores import generar_codigos_respaldo
from usuarios.models import CodigoRespaldo, Dispositivo2FA
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
VERIFICAR = "/api/v1/auth/2fa/verificar/"


@pytest.fixture(autouse=True)
def clave_de_cifrado(settings):
    settings.CLAVE_CIFRADO_2FA = Fernet.generate_key().decode()


@pytest.fixture
def cuenta_con_2fa(llaves):
    usuario = UsuarioFactory()
    secreto = pyotp.random_base32()
    dispositivo = Dispositivo2FA.objects.create(
        usuario=usuario,
        secreto_cifrado=cifrar(secreto),
        confirmado=True,
    )
    return usuario, dispositivo, secreto


def _token_temporal(api_client, usuario):
    respuesta = api_client.post(
        LOGIN,
        {"email": usuario.email, "password": PASSWORD_PRUEBA},
        format="json",
    )
    assert respuesta.status_code == 200
    return respuesta.data["token_temporal"]


def _otro_token_temporal(api_client, usuario, monkeypatch):
    siguiente_segundo = signing.b62_encode(int(time.time()) + 1)
    with monkeypatch.context() as contexto:
        contexto.setattr(signing.TimestampSigner, "timestamp", lambda self: siguiente_segundo)
        return _token_temporal(api_client, usuario)


def _verificar(api_client, token, codigo):
    return api_client.post(
        VERIFICAR,
        {"token_temporal": token, "codigo": codigo},
        format="json",
    )


def _codigo_incorrecto(secreto):
    totp = pyotp.TOTP(secreto)
    return next(codigo for codigo in ("000000", "111111", "222222") if not totp.verify(codigo, valid_window=1))


def test_codigo_correcto_completa_el_login(api_client, cuenta_con_2fa):
    usuario, dispositivo, secreto = cuenta_con_2fa

    respuesta = _verificar(api_client, _token_temporal(api_client, usuario), pyotp.TOTP(secreto).now())

    assert respuesta.status_code == 200
    assert respuesta.data["access"]
    assert respuesta.data["refresh"]
    dispositivo.refresh_from_db()
    assert dispositivo.ultimo_intervalo is not None


def test_codigo_incorrecto_no_entrega_tokens(api_client, cuenta_con_2fa):
    usuario, dispositivo, secreto = cuenta_con_2fa

    respuesta = _verificar(api_client, _token_temporal(api_client, usuario), _codigo_incorrecto(secreto))

    assert respuesta.status_code == 400
    assert respuesta.data["codigo"] == "codigo_invalido"
    assert "access" not in respuesta.data
    assert "refresh" not in respuesta.data
    dispositivo.refresh_from_db()
    assert dispositivo.ultimo_intervalo is None


def test_codigo_de_app_repetido_se_rechaza(api_client, cuenta_con_2fa, monkeypatch):
    usuario, _, secreto = cuenta_con_2fa
    codigo = pyotp.TOTP(secreto).now()

    primera = _verificar(api_client, _token_temporal(api_client, usuario), codigo)
    segunda = _verificar(api_client, _otro_token_temporal(api_client, usuario, monkeypatch), codigo)

    assert primera.status_code == 200
    assert segunda.status_code == 400
    assert segunda.data["codigo"] == "codigo_invalido"


def test_codigo_de_respaldo_es_de_un_solo_uso(api_client, cuenta_con_2fa, monkeypatch):
    usuario, _, _ = cuenta_con_2fa
    codigo = generar_codigos_respaldo(usuario)[0]

    primera = _verificar(api_client, _token_temporal(api_client, usuario), codigo)
    segunda = _verificar(api_client, _otro_token_temporal(api_client, usuario, monkeypatch), codigo)

    assert primera.status_code == 200
    assert CodigoRespaldo.objects.get(usuario=usuario, usado_en__isnull=False)
    assert segunda.status_code == 400
    assert segunda.data["codigo"] == "codigo_invalido"
