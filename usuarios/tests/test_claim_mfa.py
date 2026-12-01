"""ST-214: claim mfa y autorización reforzada para administradores."""

import pyotp
import pytest
from cryptography.fernet import Fernet
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from comun.cifrado import cifrar
from comun.roles import Rol
from usuarios.models import Dispositivo2FA
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
VERIFICAR = "/api/v1/auth/2fa/verificar/"
RENOVAR = "/api/v1/auth/token/renovar/"
USUARIOS = "/api/v1/usuarios/"
CAMBIAR_PASSWORD = "/api/v1/auth/cambiar-password/"
NUEVA_PASSWORD = "ClaveDistinta#2026Z"


@pytest.fixture(autouse=True)
def clave_de_cifrado(settings):
    settings.CLAVE_CIFRADO_2FA = Fernet.generate_key().decode()


def _login(api_client, usuario):
    return api_client.post(
        LOGIN,
        {"email": usuario.email, "password": PASSWORD_PRUEBA},
        format="json",
    )


def _completar_2fa(api_client, usuario):
    secreto = pyotp.random_base32()
    Dispositivo2FA.objects.create(
        usuario=usuario,
        secreto_cifrado=cifrar(secreto),
        confirmado=True,
    )
    token_temporal = _login(api_client, usuario).data["token_temporal"]
    return api_client.post(
        VERIFICAR,
        {"token_temporal": token_temporal, "codigo": pyotp.TOTP(secreto).now()},
        format="json",
    )


def _usar_access(api_client, token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")


def test_login_sin_2fa_no_emite_claim_mfa(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)

    respuesta = _login(api_client, admin)

    assert respuesta.status_code == 200
    assert "mfa" not in AccessToken(respuesta.data["access"])
    assert "mfa" not in RefreshToken(respuesta.data["refresh"])


def test_verificacion_2fa_emite_mfa_en_access_y_refresh(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)

    respuesta = _completar_2fa(api_client, admin)

    assert respuesta.status_code == 200
    assert AccessToken(respuesta.data["access"])["mfa"] is True
    assert RefreshToken(respuesta.data["refresh"])["mfa"] is True


def test_admin_sin_mfa_no_puede_usar_permisos_administrativos(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    acceso = _login(api_client, admin).data["access"]
    _usar_access(api_client, acceso)

    respuesta = api_client.get(USUARIOS)

    assert respuesta.status_code == 403
    assert respuesta.data["codigo"] == "requiere_configurar_2fa"


def test_admin_con_mfa_puede_usar_permisos_administrativos(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    acceso = _completar_2fa(api_client, admin).data["access"]
    _usar_access(api_client, acceso)

    assert api_client.get(USUARIOS).status_code == 200


def test_rol_no_administrador_con_mfa_sigue_sin_permiso(api_client, llaves):
    cliente = UsuarioFactory(rol=Rol.CLIENTE)
    refresh = RefreshToken.for_user(cliente)
    refresh["rol"] = Rol.CLIENTE
    refresh["mfa"] = True
    _usar_access(api_client, refresh.access_token)

    respuesta = api_client.get(USUARIOS)

    assert respuesta.status_code == 403
    assert respuesta.data["codigo"] == "sin_permiso"


def test_renovacion_conserva_el_claim_mfa(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    refresh = _completar_2fa(api_client, admin).data["refresh"]
    api_client.credentials()

    respuesta = api_client.post(RENOVAR, {"refresh": refresh}, format="json")

    assert respuesta.status_code == 200
    assert AccessToken(respuesta.data["access"])["mfa"] is True


def test_cambiar_password_conserva_mfa_y_el_acceso_administrativo(api_client, llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    acceso = _completar_2fa(api_client, admin).data["access"]
    _usar_access(api_client, acceso)

    cambio = api_client.post(
        CAMBIAR_PASSWORD,
        {
            "password_actual": PASSWORD_PRUEBA,
            "password_nueva": NUEVA_PASSWORD,
            "password_confirmacion": NUEVA_PASSWORD,
        },
        format="json",
    )

    assert cambio.status_code == 200
    assert AccessToken(cambio.data["access"])["mfa"] is True
    assert RefreshToken(cambio.data["refresh"])["mfa"] is True

    _usar_access(api_client, cambio.data["access"])
    assert api_client.get(USUARIOS).status_code == 200
