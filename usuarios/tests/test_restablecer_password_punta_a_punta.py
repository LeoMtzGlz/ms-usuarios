"""HU-19 / t-19/st-157: pruebas de punta a punta de la contraseña temporal nueva.

Complementa test_restablecer_password_usuario.py (st-156), que prueba el contrato del endpoint.
Aquí se usan los endpoints reales de inicio de sesión (HU-05), renovación (HU-07) y cambio de
contraseña (HU-11) para comprobar lo que vive la persona después del restablecimiento.
"""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from comun.roles import Rol
from usuarios.tests.factories import PASSWORD_PRUEBA
from usuarios.tests.helpers_admin import api_de, crear_usuario

pytestmark = pytest.mark.django_db

RESTABLECER = "/api/v1/usuarios/{}/restablecer-password/"
LOGIN = "/api/v1/auth/login/"
RENOVAR = "/api/v1/auth/token/renovar/"
CAMBIAR = "/api/v1/auth/cambiar-password/"
ACCESOS = "/api/v1/auth/accesos/"  # usa los permisos por defecto (IsAuthenticated + ContrasenaDefinitiva)
NUEVA = "Definitiva2026"


@pytest.fixture
def api_admin(llaves):
    return api_de(crear_usuario(Rol.ADMINISTRADOR))


@pytest.fixture
def operativo(llaves):
    return crear_usuario(Rol.OPERATIVO)


def iniciar_sesion(usuario, password):
    return APIClient().post(LOGIN, {"email": usuario.email, "password": password}, format="json")


def renovar(refresh):
    return APIClient().post(RENOVAR, {"refresh": refresh}, format="json")


def cliente_con(acceso):
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {acceso}")
    return cliente


def restablecer(api_admin, usuario):
    r = api_admin.post(RESTABLECER.format(usuario.pk))
    assert r.status_code == 200, r.data
    return r.data["contrasena_temporal"]


# --- CA2: la anterior deja de funcionar y se cierran sus sesiones ----------------------------

def test_la_contrasena_anterior_falla_en_el_login_real(api_admin, operativo):
    assert iniciar_sesion(operativo, PASSWORD_PRUEBA).status_code == 200  # antes sí entraba

    restablecer(api_admin, operativo)

    r = iniciar_sesion(operativo, PASSWORD_PRUEBA)
    assert r.status_code == 401
    assert r.data["codigo"] == "credenciales_invalidas"


def test_el_refresh_anterior_ya_no_renueva(api_admin, operativo):
    refresh_anterior = iniciar_sesion(operativo, PASSWORD_PRUEBA).data["refresh"]

    restablecer(api_admin, operativo)

    r = renovar(refresh_anterior)
    assert r.status_code == 401
    assert r.data["codigo"] == "token_invalido"


def test_el_refresh_emitido_con_la_temporal_si_renueva(api_admin, operativo):
    temporal = restablecer(api_admin, operativo)
    refresh_nuevo = iniciar_sesion(operativo, temporal).data["refresh"]

    r = renovar(refresh_nuevo)

    assert r.status_code == 200
    assert AccessToken(r.data["access"])["debe_cambiar_password"] is True


def test_un_segundo_restablecimiento_invalida_la_primera_temporal(api_admin, operativo):
    primera = restablecer(api_admin, operativo)
    segunda = restablecer(api_admin, operativo)

    assert iniciar_sesion(operativo, primera).status_code == 401
    assert iniciar_sesion(operativo, segunda).status_code == 200


# --- CA3: debe cambiarla al entrar ----------------------------------------------------------

def test_la_contrasena_temporal_entra_y_el_token_exige_cambiarla(api_admin, operativo):
    temporal = restablecer(api_admin, operativo)

    r = iniciar_sesion(operativo, temporal)

    assert r.status_code == 200
    acceso = AccessToken(r.data["access"])
    assert acceso["rol"] == Rol.OPERATIVO
    assert acceso["debe_cambiar_password"] is True


def test_con_la_temporal_no_puede_usar_la_api_hasta_cambiarla(api_admin, operativo):
    temporal = restablecer(api_admin, operativo)
    sesion_temporal = cliente_con(iniciar_sesion(operativo, temporal).data["access"])

    bloqueado = sesion_temporal.get(ACCESOS)
    assert bloqueado.status_code == 403
    assert bloqueado.data["codigo"] == "debe_cambiar_password"

    cambio = sesion_temporal.post(
        CAMBIAR,
        {"password_actual": temporal, "password_nueva": NUEVA, "password_confirmacion": NUEVA},
        format="json",
    )
    assert cambio.status_code == 200, cambio.data

    sesion = iniciar_sesion(operativo, NUEVA)
    assert sesion.status_code == 200
    assert AccessToken(sesion.data["access"])["debe_cambiar_password"] is False
    assert cliente_con(sesion.data["access"]).get(ACCESOS).status_code == 200
    assert iniciar_sesion(operativo, temporal).status_code == 401  # la temporal ya no sirve
