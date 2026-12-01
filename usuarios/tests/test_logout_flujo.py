"""Pruebas de HU-08/ST-96: logout con tokens del login real y su evento en la bitácora (ST-95).

Complementan a test_logout.py (ST-94), que prueba las validaciones del endpoint con tokens
generados a mano. Aquí cada sesión sale de POST /api/v1/auth/login/, como en la app.
"""
import json

import pytest
from rest_framework.test import APIClient

from comun.models import EventoAuditoria
from comun.roles import Rol

from .factories import PASSWORD_PRUEBA, UsuarioFactory
from .helpers_admin import api_de

pytestmark = pytest.mark.django_db

URL_LOGIN = "/api/v1/auth/login/"
URL_RENOVAR = "/api/v1/auth/token/renovar/"
URL_LOGOUT = "/api/v1/auth/logout/"
URL_AUDITORIA = "/api/v1/auditoria/"


@pytest.fixture(autouse=True)
def preparacion(settings, llaves):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def _iniciar_sesion(usuario):
    """Login real en un cliente propio (un dispositivo). Devuelve (cliente, access, refresh)."""
    cliente = APIClient()
    login = cliente.post(URL_LOGIN, {"email": usuario.email, "password": PASSWORD_PRUEBA}, format="json")
    assert login.status_code == 200, login.data
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    return cliente, login.data["access"], login.data["refresh"]


def _logout(cliente, refresh, **extra):
    return cliente.post(URL_LOGOUT, {"refresh": refresh}, format="json", **extra)


def _renovar(refresh):
    """Renueva desde un cliente sin sesión, como lo hace la app con el refresh guardado."""
    return APIClient().post(URL_RENOVAR, {"refresh": refresh}, format="json")


def _eventos_logout():
    return EventoAuditoria.objects.filter(accion="logout")


# --- Después del logout el refresh no renueva -------------------------------------------


def test_tras_logout_el_refresh_del_login_no_renueva(usuario):
    cliente, _, refresh = _iniciar_sesion(usuario)

    assert _logout(cliente, refresh).status_code == 200

    respuesta = _renovar(refresh)
    assert respuesta.status_code == 401
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "token_invalido"
    assert "access" not in cuerpo and "refresh" not in cuerpo


def test_logout_con_el_refresh_ya_renovado(usuario):
    """Con rotación (ST-89) la app guarda el refresh nuevo; cerrar sesión con ese también lo revoca."""
    cliente, _, refresh_login = _iniciar_sesion(usuario)
    renovacion = _renovar(refresh_login)
    assert renovacion.status_code == 200, renovacion.data
    refresh_nuevo = renovacion.data["refresh"]
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {renovacion.data['access']}")

    assert _logout(cliente, refresh_nuevo).status_code == 200

    assert _renovar(refresh_nuevo).status_code == 401
    assert _renovar(refresh_login).status_code == 401


def test_logout_solo_cierra_la_sesion_de_ese_refresh(usuario):
    """HU-08 cierra una sesión; las de otros dispositivos siguen (cerrar todas es HU-09)."""
    dispositivo_a, _, refresh_a = _iniciar_sesion(usuario)
    _, _, refresh_b = _iniciar_sesion(usuario)

    assert _logout(dispositivo_a, refresh_a).status_code == 200

    assert _renovar(refresh_a).status_code == 401
    assert _renovar(refresh_b).status_code == 200


# --- Logout repetido no falla -----------------------------------------------------------


def test_logout_repetido_no_falla_y_registra_cada_cierre(usuario):
    cliente, _, refresh = _iniciar_sesion(usuario)

    primera = _logout(cliente, refresh)
    segunda = _logout(cliente, refresh)

    assert primera.status_code == 200, primera.data
    assert segunda.status_code == 200, segunda.data
    assert segunda.data["mensaje"] == "Sesión cerrada correctamente."
    assert _renovar(refresh).status_code == 401
    assert _eventos_logout().filter(usuario=usuario).count() == 2


# --- El cierre queda en la bitácora (ST-95) ---------------------------------------------


def test_logout_registra_el_evento_con_usuario_ip_y_user_agent(usuario):
    cliente, _, refresh = _iniciar_sesion(usuario)

    respuesta = _logout(cliente, refresh, HTTP_USER_AGENT="Pruebas ST-96", REMOTE_ADDR="203.0.113.7")

    assert respuesta.status_code == 200
    evento = _eventos_logout().get()
    assert evento.usuario == usuario
    assert evento.resultado == "ok"
    assert evento.ip == "203.0.113.7"
    assert evento.user_agent == "Pruebas ST-96"
    assert evento.detalles == {}


def test_el_evento_de_logout_no_guarda_tokens(usuario):
    cliente, access, refresh = _iniciar_sesion(usuario)

    assert _logout(cliente, refresh).status_code == 200

    evento = _eventos_logout().get()
    guardado = json.dumps(
        [evento.accion, evento.resultado, evento.user_agent, evento.detalles], ensure_ascii=False
    )
    assert refresh not in guardado
    assert access not in guardado


def _sin_access(cliente, access, refresh, ajeno):
    cliente.credentials()
    return _logout(cliente, refresh)


def _sin_refresh(cliente, access, refresh, ajeno):
    return cliente.post(URL_LOGOUT, {}, format="json")


def _refresh_invalido(cliente, access, refresh, ajeno):
    return _logout(cliente, "token-invalido")


def _refresh_de_otro_usuario(cliente, access, refresh, ajeno):
    return _logout(cliente, ajeno)


def _access_como_refresh(cliente, access, refresh, ajeno):
    return _logout(cliente, access)


@pytest.mark.parametrize(
    ("intento", "estado"),
    [
        (_sin_access, 401),
        (_sin_refresh, 400),
        (_refresh_invalido, 401),
        (_refresh_de_otro_usuario, 403),
        (_access_como_refresh, 401),
    ],
    ids=["sin_access", "sin_refresh", "refresh_invalido", "refresh_de_otro_usuario", "access_como_refresh"],
)
def test_un_logout_rechazado_no_registra_evento_ni_revoca(usuario, intento, estado):
    cliente, access, refresh = _iniciar_sesion(usuario)
    _, _, refresh_ajeno = _iniciar_sesion(UsuarioFactory())

    respuesta = intento(cliente, access, refresh, refresh_ajeno)

    assert respuesta.status_code == estado
    assert not _eventos_logout().exists()
    assert _renovar(refresh).status_code == 200
    assert _renovar(refresh_ajeno).status_code == 200


def test_si_falla_la_bitacora_el_logout_responde_200_y_revoca(usuario, monkeypatch):
    """registrar_evento() atrapa el error: el usuario cierra sesión aunque no se guarde el evento."""
    cliente, _, refresh = _iniciar_sesion(usuario)

    def fallar(*args, **kwargs):
        raise RuntimeError("bitácora caída")

    monkeypatch.setattr(EventoAuditoria.objects, "create", fallar)

    respuesta = _logout(cliente, refresh)

    assert respuesta.status_code == 200
    assert _renovar(refresh).status_code == 401
    monkeypatch.undo()
    assert not _eventos_logout().exists()


def test_el_admin_ve_el_logout_en_la_bitacora(usuario):
    cliente, _, refresh = _iniciar_sesion(usuario)
    assert _logout(cliente, refresh).status_code == 200

    admin = UsuarioFactory(rol=Rol.ADMINISTRADOR)
    respuesta = api_de(admin).get(URL_AUDITORIA, {"accion": "logout"})

    assert respuesta.status_code == 200
    filas = respuesta.json()["results"]
    assert len(filas) == 1
    assert filas[0]["accion"] == "logout"
    assert filas[0]["resultado"] == "ok"
    assert str(filas[0]["usuario"]) == str(usuario.pk)
