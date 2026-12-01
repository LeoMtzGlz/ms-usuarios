"""t-14/st-133: pruebas de PATCH /api/v1/usuarios/{id}/rol/ (HU-14)."""

import json
import logging
import uuid

import pytest

from comun.models import EventoAuditoria
from comun.roles import Rol
from usuarios.tests.helpers_admin import api_de, crear_usuario

CAMBIAR_ROL = "/api/v1/usuarios/{}/rol/"


@pytest.fixture
def admin(db, llaves):
    return crear_usuario(Rol.ADMINISTRADOR)


@pytest.fixture
def api_admin(admin):
    return api_de(admin)


@pytest.fixture
def usuario(db, llaves):
    return crear_usuario(Rol.CLIENTE)


def eventos_de_rol(caplog):
    registros = [json.loads(r.message) for r in caplog.records if r.name == "svc.auditoria"]
    return [e for e in registros if e["accion"] == "rol_cambiado"]


@pytest.mark.django_db
class TestCambiarRol:
    @pytest.mark.parametrize("nuevo_rol", [Rol.OPERATIVO, Rol.ADMINISTRADOR, Rol.CLIENTE])
    def test_admin_cambia_rol_valido(self, api_admin, nuevo_rol):
        rol_inicial = Rol.CLIENTE if nuevo_rol != Rol.CLIENTE else Rol.OPERATIVO
        objetivo = crear_usuario(rol_inicial)

        r = api_admin.patch(CAMBIAR_ROL.format(objetivo.pk), {"rol": nuevo_rol}, format="json")

        assert r.status_code == 200
        assert r.data == {"id": str(objetivo.pk), "rol": nuevo_rol}
        objetivo.refresh_from_db()
        assert objetivo.rol == nuevo_rol

    def test_incrementa_token_version_para_revocar_sesion(self, api_admin):
        degradado = crear_usuario(Rol.ADMINISTRADOR)
        version_inicial = degradado.token_version

        r = api_admin.patch(CAMBIAR_ROL.format(degradado.pk), {"rol": Rol.OPERATIVO}, format="json")

        assert r.status_code == 200
        degradado.refresh_from_db()
        assert degradado.token_version == version_inicial + 1

    def test_registra_evento_en_bitacora_con_rol_anterior_y_nuevo(self, api_admin, admin, usuario, caplog):
        with caplog.at_level(logging.INFO, logger="svc.auditoria"):
            r = api_admin.patch(CAMBIAR_ROL.format(usuario.pk), {"rol": Rol.OPERATIVO}, format="json")

        assert r.status_code == 200
        [evento_log] = eventos_de_rol(caplog)
        assert evento_log["usuario_id"] == str(admin.pk)
        assert evento_log["detalles"] == {
            "usuario_id": str(usuario.pk),
            "rol_anterior": Rol.CLIENTE,
            "rol_nuevo": Rol.OPERATIVO,
        }

        fila = EventoAuditoria.objects.get(accion="rol_cambiado")
        assert fila.usuario == admin
        assert fila.detalles == {
            "usuario_id": str(usuario.pk),
            "rol_anterior": Rol.CLIENTE,
            "rol_nuevo": Rol.OPERATIVO,
        }

    def test_enviar_el_mismo_rol_no_duplica_evento_ni_incrementa_version(self, api_admin, usuario, caplog):
        version_inicial = usuario.token_version
        with caplog.at_level(logging.INFO, logger="svc.auditoria"):
            r = api_admin.patch(CAMBIAR_ROL.format(usuario.pk), {"rol": Rol.CLIENTE}, format="json")

        assert r.status_code == 200
        usuario.refresh_from_db()
        assert usuario.token_version == version_inicial
        assert eventos_de_rol(caplog) == []
        assert not EventoAuditoria.objects.filter(accion="rol_cambiado").exists()


@pytest.mark.django_db
class TestReglasYPermisosCambioRol:
    @pytest.mark.parametrize("rol_destino", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_admin_no_puede_quitarse_ni_cambiarse_su_propio_rol(self, api_admin, admin, rol_destino):
        r = api_admin.patch(CAMBIAR_ROL.format(admin.pk), {"rol": rol_destino}, format="json")

        assert r.status_code == 400
        admin.refresh_from_db()
        assert admin.rol == Rol.ADMINISTRADOR

    @pytest.mark.parametrize("rol_solicitante", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_no_administrador_es_rechazado_con_403(self, usuario, rol_solicitante):
        cliente_no_admin = api_de(crear_usuario(rol_solicitante))
        r = cliente_no_admin.patch(CAMBIAR_ROL.format(usuario.pk), {"rol": Rol.OPERATIVO}, format="json")

        assert r.status_code == 403
        usuario.refresh_from_db()
        assert usuario.rol == Rol.CLIENTE

    def test_sin_token_responde_401(self, api_client, usuario):
        r = api_client.patch(CAMBIAR_ROL.format(usuario.pk), {"rol": Rol.OPERATIVO}, format="json")
        assert r.status_code == 401

    def test_rol_invalido_responde_400(self, api_admin, usuario):
        r = api_admin.patch(CAMBIAR_ROL.format(usuario.pk), {"rol": "superadmin"}, format="json")

        assert r.status_code == 400
        usuario.refresh_from_db()
        assert usuario.rol == Rol.CLIENTE

    def test_usuario_inexistente_responde_404(self, api_admin):
        r = api_admin.patch(CAMBIAR_ROL.format(uuid.uuid4()), {"rol": Rol.OPERATIVO}, format="json")
        assert r.status_code == 404

    @pytest.mark.parametrize("metodo", ["get", "post", "put", "delete"])
    def test_solo_acepta_patch(self, api_admin, usuario, metodo):
        r = getattr(api_admin, metodo)(CAMBIAR_ROL.format(usuario.pk))
        assert r.status_code == 405
        