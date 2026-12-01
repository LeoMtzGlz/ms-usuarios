"""t-32/st-216 (HU-32): pruebas de aceptación "Exigir 2FA a los administradores".

Criterio principal: un administrador sin segundo factor no accede a los endpoints de
administrador. Las pruebas usan solo la API pública (login, 2fa/activar, 2fa/confirmar,
2fa/verificar) para comprobar el flujo completo, sin fabricar tokens a mano.
"""
import time

import pyotp
import pytest
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from comun.roles import Rol
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
ACTIVAR = "/api/v1/auth/2fa/activar/"
CONFIRMAR = "/api/v1/auth/2fa/confirmar/"
VERIFICAR = "/api/v1/auth/2fa/verificar/"
DESACTIVAR = "/api/v1/auth/2fa/desactivar/"
PERFIL = "/api/v1/auth/perfil/"
USUARIOS = "/api/v1/usuarios/"
AUDITORIA = "/api/v1/auditoria/"
PASO_TOTP = 30


@pytest.fixture(autouse=True)
def clave_de_cifrado(settings):
    settings.CLAVE_CIFRADO_2FA = Fernet.generate_key().decode()


def _cliente_con(access):
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return cliente


def _login(usuario):
    respuesta = APIClient().post(LOGIN, {"email": usuario.email, "password": PASSWORD_PRUEBA}, format="json")
    assert respuesta.status_code == 200, respuesta.data
    return respuesta.data


def _codigo_siguiente(secreto):
    """Código del siguiente intervalo: el de ahora ya se gastó al confirmar (no se reutiliza)."""
    return pyotp.TOTP(secreto).at(time.time() + PASO_TOTP)


def _activar_y_confirmar(cliente):
    secreto = cliente.post(ACTIVAR).data["secreto"]
    respuesta = cliente.post(CONFIRMAR, {"codigo": pyotp.TOTP(secreto).now()}, format="json")
    assert respuesta.status_code == 200, respuesta.data
    return secreto


def _sesion_con_2fa(usuario, secreto):
    token_temporal = _login(usuario)["token_temporal"]
    respuesta = APIClient().post(
        VERIFICAR, {"token_temporal": token_temporal, "codigo": _codigo_siguiente(secreto)}, format="json"
    )
    assert respuesta.status_code == 200, respuesta.data
    return respuesta.data["access"]


def _no_entra_a_admin(cliente):
    for metodo, url in (("get", USUARIOS), ("get", AUDITORIA), ("post", USUARIOS)):
        respuesta = getattr(cliente, metodo)(url, {}, format="json")
        assert respuesta.status_code == 403, (metodo, url, respuesta.status_code)
        assert respuesta.data["codigo"] == "requiere_configurar_2fa", (metodo, url)


# --- Criterio: admin sin 2FA no accede --------------------------------------------------

def test_admin_sin_2fa_no_accede_a_endpoints_de_admin(llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    tokens = _login(admin)
    assert "token_temporal" not in tokens  # no tiene 2FA: el login entrega tokens directos
    _no_entra_a_admin(_cliente_con(tokens["access"]))


def test_admin_sin_2fa_no_puede_cambiar_roles_ni_desactivar_usuarios(llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    otro = UsuarioFactory()
    cliente = _cliente_con(_login(admin)["access"])

    rol = cliente.patch(f"{USUARIOS}{otro.pk}/rol/", {"rol": Rol.OPERATIVO}, format="json")
    desactivar = cliente.post(f"{USUARIOS}{otro.pk}/desactivar/", {}, format="json")

    assert (rol.status_code, desactivar.status_code) == (403, 403)
    otro.refresh_from_db()
    assert otro.rol == Rol.CLIENTE and otro.is_active


def test_admin_sin_2fa_si_puede_configurarlo_y_ver_su_perfil(llaves):
    """El bloqueo es solo para lo administrativo: puede entrar a configurar su 2FA."""
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    cliente = _cliente_con(_login(admin)["access"])
    assert cliente.get(PERFIL).status_code == 200
    assert cliente.post(ACTIVAR).status_code == 200


def test_admin_con_2fa_activo_pero_token_sin_verificar_no_accede(llaves):
    """Tener 2FA configurado no basta: el token tiene que venir de 2fa/verificar."""
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    cliente = _cliente_con(_login(admin)["access"])
    _activar_y_confirmar(cliente)  # activó el 2FA con su sesión vieja (sin mfa)
    _no_entra_a_admin(cliente)


# --- Camino correcto -----------------------------------------------------------------------

def test_admin_que_configura_2fa_y_lo_verifica_si_accede(llaves):
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    secreto = _activar_y_confirmar(_cliente_con(_login(admin)["access"]))

    assert "token_temporal" in _login(admin)  # ahora el login pide el segundo factor
    cliente = _cliente_con(_sesion_con_2fa(admin, secreto))

    assert cliente.get(USUARIOS).status_code == 200
    assert cliente.get(AUDITORIA).status_code == 200


def test_admin_no_puede_desactivar_su_2fa(llaves):
    """HU-32 + ST-215: aunque tenga sesión con 2FA, un administrador no lo desactiva."""
    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    secreto = _activar_y_confirmar(_cliente_con(_login(admin)["access"]))
    cliente = _cliente_con(_sesion_con_2fa(admin, secreto))

    respuesta = cliente.post(
        DESACTIVAR, {"password": PASSWORD_PRUEBA, "codigo": pyotp.TOTP(secreto).now()}, format="json"
    )

    assert respuesta.status_code == 403
    assert respuesta.data["codigo"] == "admin_requiere_2fa"
    assert cliente.get(USUARIOS).status_code == 200  # sigue siendo administrador con 2FA


# --- Otros roles no cambian ------------------------------------------------------------------

@pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
def test_otros_roles_con_2fa_siguen_sin_permiso(llaves, rol):
    usuario = UsuarioFactory(rol=rol)
    secreto = _activar_y_confirmar(_cliente_con(_login(usuario)["access"]))
    cliente = _cliente_con(_sesion_con_2fa(usuario, secreto))

    respuesta = cliente.get(USUARIOS)

    assert respuesta.status_code == 403
    assert respuesta.data["codigo"] == "sin_permiso"