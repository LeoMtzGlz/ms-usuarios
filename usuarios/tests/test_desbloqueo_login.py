"""t-20/st-160: después de desbloquear, el usuario puede entrar (HU-20).

Estas pruebas usan el login real con Axes encendido: el usuario se bloquea con intentos fallidos,
un administrador lo desbloquea con POST /api/v1/usuarios/{id}/desbloquear/ (st-159) y luego
entra con su contraseña. El contrato del endpoint (respuesta, bitácora, permisos) está en
test_desbloquear_usuario.py.
"""

import pytest
from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from comun.roles import Rol
from usuarios.tests.factories import PASSWORD_PRUEBA
from usuarios.tests.helpers_admin import api_de, crear_usuario

LOGIN = "/api/v1/auth/login/"
DESBLOQUEAR = "/api/v1/usuarios/{}/desbloquear/"
PERFIL = "/api/v1/auth/perfil/"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def limite_de_login_limpio(db):
    """El login tiene un límite de 10 peticiones por minuto por IP (t-24/st-179) guardado en la
    caché; se limpia para que no se mezcle entre pruebas."""
    call_command("createcachetable", verbosity=0)
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin(llaves):
    return crear_usuario(Rol.ADMINISTRADOR)


@pytest.fixture
def cliente(llaves):
    return crear_usuario(Rol.CLIENTE)


def navegador(ip="10.0.0.1"):
    """Un cliente HTTP sin sesión que se conecta desde `ip`."""
    return APIClient(REMOTE_ADDR=ip)


def entrar(http, identificador, password=PASSWORD_PRUEBA):
    return http.post(LOGIN, {"email": identificador, "password": password}, format="json")


def bloquear(http, identificador):
    """Falla el login hasta el límite de Axes y comprueba que ya ni la contraseña correcta entra."""
    for _ in range(settings.AXES_FAILURE_LIMIT):
        entrar(http, identificador, "incorrecta")
    respuesta = entrar(http, identificador)
    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "cuenta_bloqueada"


def desbloquear(admin, usuario):
    respuesta = api_de(admin).post(DESBLOQUEAR.format(usuario.pk))
    assert respuesta.status_code == 200
    assert respuesta.data["bloqueada"] is False
    return respuesta


def assert_entra(respuesta):
    assert respuesta.status_code == 200
    assert {"access", "refresh"} <= respuesta.json().keys()


@pytest.mark.usefixtures("axes_habilitado")
class TestEntraDespuesDeDesbloquear:
    def test_entra_con_su_correo_y_el_token_sirve(self, admin, cliente):
        http = navegador()
        bloquear(http, cliente.email)

        desbloquear(admin, cliente)
        respuesta = entrar(http, cliente.email)

        assert_entra(respuesta)
        sesion = APIClient()
        sesion.credentials(HTTP_AUTHORIZATION=f"Bearer {respuesta.json()['access']}")
        perfil = sesion.get(PERFIL)
        assert perfil.status_code == 200
        assert perfil.data["correo"] == cliente.email

    def test_entra_con_su_telefono(self, admin, cliente):
        http = navegador()
        bloquear(http, cliente.telefono)

        desbloquear(admin, cliente)

        assert_entra(entrar(http, cliente.telefono))

    def test_entra_aunque_escriba_el_correo_con_mayusculas(self, admin, cliente):
        http = navegador()
        bloquear(http, cliente.email.upper())

        desbloquear(admin, cliente)

        assert_entra(entrar(http, cliente.email.upper()))
        assert_entra(entrar(http, cliente.email))

    def test_entra_desde_todas_las_ip_donde_quedo_bloqueado(self, admin, cliente):
        casa, oficina = navegador("10.0.0.1"), navegador("10.0.0.2")
        bloquear(casa, cliente.email)
        bloquear(oficina, cliente.email)

        respuesta = desbloquear(admin, cliente)

        assert respuesta.data["intentos_reiniciados"] == 2
        assert_entra(entrar(casa, cliente.email))
        assert_entra(entrar(oficina, cliente.email))


@pytest.mark.usefixtures("axes_habilitado")
class TestElDesbloqueoReiniciaElContador:
    def test_vuelve_a_tener_todos_sus_intentos(self, admin, cliente):
        http = navegador()
        bloquear(http, cliente.email)
        desbloquear(admin, cliente)
        cache.clear()  # solo el límite por minuto del login; los intentos de Axes viven en la BD

        for _ in range(settings.AXES_FAILURE_LIMIT - 1):
            assert entrar(http, cliente.email, "incorrecta").status_code == 401

        assert_entra(entrar(http, cliente.email))

    def test_si_vuelve_a_fallar_se_bloquea_otra_vez(self, admin, cliente):
        http = navegador()
        bloquear(http, cliente.email)
        desbloquear(admin, cliente)
        cache.clear()

        bloquear(http, cliente.email)


@pytest.mark.usefixtures("axes_habilitado")
class TestSinDesbloqueoNoEntra:
    def test_desbloquear_otra_cuenta_no_lo_deja_entrar(self, admin, cliente):
        otro = crear_usuario(Rol.CLIENTE)
        http_cliente, http_otro = navegador("10.0.0.1"), navegador("10.0.0.2")
        bloquear(http_cliente, cliente.email)
        bloquear(http_otro, otro.email)

        desbloquear(admin, otro)

        assert entrar(http_cliente, cliente.email).json()["codigo"] == "cuenta_bloqueada"
        assert_entra(entrar(http_otro, otro.email))

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_si_no_lo_desbloquea_un_admin_sigue_sin_entrar(self, cliente, rol):
        http = navegador()
        bloquear(http, cliente.email)

        intento = api_de(crear_usuario(rol)).post(DESBLOQUEAR.format(cliente.pk))

        assert intento.status_code == 403
        assert entrar(http, cliente.email).json()["codigo"] == "cuenta_bloqueada"
