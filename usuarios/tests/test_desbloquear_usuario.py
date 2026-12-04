"""t-20/st-159: POST /api/v1/usuarios/{id}/desbloquear/ (HU-20).

Estas pruebas revisan el contrato del endpoint: reinicia los intentos con axes reset, solo de esa
cuenta, queda en la bitácora y solo lo usan administradores. Que después de desbloquear el usuario
pueda entrar con el login real son las pruebas de st-160.
"""

import uuid

import pytest
from axes.models import AccessAttempt
from django.conf import settings

from comun.models import EventoAuditoria
from comun.roles import Rol
from usuarios.bloqueos import con_bloqueada
from usuarios.models import Usuario
from usuarios.tests.helpers_admin import api_de, crear_usuario

DESBLOQUEAR = "/api/v1/usuarios/{}/desbloquear/"
LOGIN = "/api/v1/auth/login/"


@pytest.fixture
def admin(db, llaves):
    return crear_usuario(Rol.ADMINISTRADOR)


@pytest.fixture
def api_admin(admin):
    return api_de(admin)


@pytest.fixture
def usuario(db, llaves):
    return crear_usuario(Rol.CLIENTE)


def bloquear(identificador, ip="10.0.0.1"):
    """Un intento como los que guarda Axes al llegar al límite de fallos."""
    return AccessAttempt.objects.create(
        username=identificador,
        ip_address=ip,
        user_agent="pruebas",
        http_accept="*/*",
        path_info=LOGIN,
        get_data="",
        post_data="",
        failures_since_start=settings.AXES_FAILURE_LIMIT,
    )


def esta_bloqueada(usuario):
    return con_bloqueada(Usuario.objects.filter(pk=usuario.pk)).get().bloqueada


@pytest.mark.django_db
class TestDesbloqueo:
    def test_reinicia_los_intentos_de_una_cuenta_bloqueada_por_el_login(
        self, api_client, api_admin, usuario, axes_habilitado
    ):
        for _ in range(settings.AXES_FAILURE_LIMIT):
            api_client.post(LOGIN, {"email": usuario.email, "password": "incorrecta"}, format="json")
        assert esta_bloqueada(usuario)

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.status_code == 200
        assert r.data == {"id": str(usuario.pk), "bloqueada": False, "intentos_reiniciados": 1}
        assert not AccessAttempt.objects.filter(username=usuario.email.lower()).exists()
        assert not esta_bloqueada(usuario)

    def test_reinicia_los_intentos_hechos_con_su_telefono(self, api_admin, usuario):
        bloquear(usuario.telefono)

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.data["intentos_reiniciados"] == 1
        assert not esta_bloqueada(usuario)

    def test_reinicia_los_intentos_desde_todas_las_ip(self, api_admin, usuario):
        bloquear(usuario.email, ip="10.0.0.1")
        bloquear(usuario.email, ip="10.0.0.2")
        bloquear(usuario.telefono, ip="10.0.0.3")

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.data["intentos_reiniciados"] == 3
        assert not AccessAttempt.objects.exists()

    def test_encuentra_la_cuenta_aunque_su_correo_tenga_mayusculas(self, api_admin, db, llaves):
        usuario = crear_usuario(Rol.CLIENTE, email="Ana.Lopez@Ejemplo.com")
        bloquear("ana.lopez@ejemplo.com")  # Axes guarda el correo en minúsculas (usuarios/axes.py)

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.data["intentos_reiniciados"] == 1
        assert not esta_bloqueada(usuario)

    def test_reinicia_intentos_guardados_con_otras_mayusculas(self, api_admin, usuario):
        """bloqueos.py considera bloqueada la cuenta sin importar mayúsculas; el desbloqueo también."""
        bloquear(usuario.email.upper())
        assert esta_bloqueada(usuario)

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.data["intentos_reiniciados"] == 1
        assert r.data["bloqueada"] is False
        assert not esta_bloqueada(usuario)

    def test_sin_telefono_no_borra_intentos_sin_usuario(self, api_admin, db, llaves):
        usuario = crear_usuario(Rol.CLIENTE, telefono=None)
        bloquear(None)  # Axes puede guardar intentos sin identificador

        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.data["intentos_reiniciados"] == 0
        assert AccessAttempt.objects.filter(username__isnull=True).count() == 1

    def test_no_toca_los_intentos_de_otras_cuentas(self, api_admin, usuario):
        otro = crear_usuario(Rol.CLIENTE)
        bloquear(usuario.email)
        bloquear(otro.email)

        api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert esta_bloqueada(otro)
        assert AccessAttempt.objects.filter(username=otro.email).count() == 1

    def test_si_no_estaba_bloqueada_responde_200_sin_cambios(self, api_admin, usuario):
        r = api_admin.post(DESBLOQUEAR.format(usuario.pk))

        assert r.status_code == 200
        assert r.data == {"id": str(usuario.pk), "bloqueada": False, "intentos_reiniciados": 0}

    def test_no_cambia_los_datos_de_la_cuenta(self, api_admin, usuario):
        bloquear(usuario.email)
        campos = ("email", "telefono", "rol", "estado", "is_active", "token_version", "password")
        antes = {c: getattr(usuario, c) for c in campos}

        api_admin.post(DESBLOQUEAR.format(usuario.pk))

        usuario.refresh_from_db()
        assert {c: getattr(usuario, c) for c in campos} == antes


@pytest.mark.django_db
class TestBitacora:
    """Criterio 2 de HU-20: queda en la bitácora."""

    def test_registra_quien_la_desbloqueo_y_a_quien(self, api_admin, admin, usuario):
        bloquear(usuario.email)

        api_admin.post(DESBLOQUEAR.format(usuario.pk))

        [evento] = EventoAuditoria.objects.filter(accion="usuario_desbloqueado")
        assert evento.usuario_id == admin.pk
        assert evento.resultado == "ok"
        assert evento.detalles == {"desbloqueado_id": str(usuario.pk), "intentos_reiniciados": 1}

    def test_si_el_usuario_no_existe_no_hay_evento(self, api_admin):
        api_admin.post(DESBLOQUEAR.format(uuid.uuid4()))

        assert not EventoAuditoria.objects.filter(accion="usuario_desbloqueado").exists()


@pytest.mark.django_db
class TestPermisos:
    def test_sin_token_responde_401(self, api_client, usuario):
        bloquear(usuario.email)

        r = api_client.post(DESBLOQUEAR.format(usuario.pk))

        assert r.status_code == 401
        assert esta_bloqueada(usuario)

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_un_no_administrador_recibe_403_y_no_desbloquea(self, usuario, rol):
        bloquear(usuario.email)

        r = api_de(crear_usuario(rol)).post(DESBLOQUEAR.format(usuario.pk))

        assert r.status_code == 403
        assert esta_bloqueada(usuario)

    def test_un_usuario_que_no_existe_responde_404(self, api_admin):
        r = api_admin.post(DESBLOQUEAR.format(uuid.uuid4()))

        assert r.status_code == 404
        assert r.data["codigo"] == "no_encontrado"

    @pytest.mark.parametrize("metodo", ["get", "put", "patch", "delete"])
    def test_otro_metodo_distinto_de_post_responde_405(self, api_admin, usuario, metodo):
        r = getattr(api_admin, metodo)(DESBLOQUEAR.format(usuario.pk))

        assert r.status_code == 405
