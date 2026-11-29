"""t-19/st-156: POST /api/v1/usuarios/{id}/restablecer-password/ (HU-19).

Estas pruebas revisan el contrato del endpoint: respuesta, hash, sesiones, bitácora y permisos.
Que la contraseña anterior deje de servir en el inicio de sesión y que la temporal entre y obligue
a cambiarla, con los endpoints reales, son las pruebas de st-157.
"""

import logging
import uuid

import pytest

from comun.models import EventoAuditoria
from comun.roles import Rol
from usuarios.anonimizacion import anonimizar_usuario
from usuarios.contrasenas import LONGITUD_TEMPORAL
from usuarios.tests.factories import PASSWORD_PRUEBA
from usuarios.tests.helpers_admin import api_de, crear_usuario

RESTABLECER = "/api/v1/usuarios/{}/restablecer-password/"


@pytest.fixture
def admin(db, llaves):
    return crear_usuario(Rol.ADMINISTRADOR)


@pytest.fixture
def api_admin(admin):
    return api_de(admin)


@pytest.fixture
def operativo(db, llaves):
    return crear_usuario(Rol.OPERATIVO)


@pytest.mark.django_db
class TestRespuesta:
    def test_responde_200_con_el_id_y_la_contrasena_temporal(self, api_admin, operativo):
        r = api_admin.post(RESTABLECER.format(operativo.pk))

        assert r.status_code == 200
        assert set(r.data) == {"id", "contrasena_temporal"}
        assert r.data["id"] == str(operativo.pk)
        assert len(r.data["contrasena_temporal"]) == LONGITUD_TEMPORAL

    def test_no_permite_guardar_la_respuesta_en_cache(self, api_admin, operativo):
        r = api_admin.post(RESTABLECER.format(operativo.pk))

        assert r["Cache-Control"] == "no-store"

    def test_usa_el_generador_de_la_contrasena_temporal_de_hu_15(self, api_admin, operativo, monkeypatch):
        monkeypatch.setattr("usuarios.views_admin.generar_contrasena_temporal", lambda: "Temporal-Fija-9")

        r = api_admin.post(RESTABLECER.format(operativo.pk))

        assert r.data["contrasena_temporal"] == "Temporal-Fija-9"

    def test_cada_llamada_genera_una_contrasena_distinta(self, api_admin, operativo):
        primera = api_admin.post(RESTABLECER.format(operativo.pk)).data["contrasena_temporal"]
        segunda = api_admin.post(RESTABLECER.format(operativo.pk)).data["contrasena_temporal"]

        assert primera != segunda

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO, Rol.ADMINISTRADOR])
    def test_funciona_con_cualquier_rol(self, api_admin, rol):
        objetivo = crear_usuario(rol)

        assert api_admin.post(RESTABLECER.format(objetivo.pk)).status_code == 200

    def test_la_contrasena_no_vuelve_a_aparecer_en_otras_respuestas(self, api_admin, operativo):
        temporal = api_admin.post(RESTABLECER.format(operativo.pk)).data["contrasena_temporal"]

        listado = api_admin.get("/api/v1/usuarios/")

        assert temporal not in listado.content.decode()


@pytest.mark.django_db
class TestEfectosEnLaCuenta:
    """Criterios 2 y 3 de HU-19: la anterior deja de servir, se invalidan sus refresh tokens y debe cambiarla."""

    def test_guarda_la_contrasena_temporal_con_hash(self, api_admin, operativo):
        temporal = api_admin.post(RESTABLECER.format(operativo.pk)).data["contrasena_temporal"]

        operativo.refresh_from_db()
        assert operativo.check_password(temporal)
        assert temporal not in operativo.password  # el hash no contiene el texto

    def test_la_contrasena_anterior_deja_de_funcionar(self, api_admin, operativo):
        api_admin.post(RESTABLECER.format(operativo.pk))

        operativo.refresh_from_db()
        assert not operativo.check_password(PASSWORD_PRUEBA)

    def test_cierra_sus_sesiones(self, api_admin, operativo):
        version = operativo.token_version

        api_admin.post(RESTABLECER.format(operativo.pk))

        operativo.refresh_from_db()
        assert operativo.token_version == version + 1

    def test_debe_cambiarla_al_entrar(self, api_admin, operativo):
        assert operativo.debe_cambiar_password is False

        api_admin.post(RESTABLECER.format(operativo.pk))

        operativo.refresh_from_db()
        assert operativo.debe_cambiar_password is True

    def test_no_cambia_los_demas_datos_de_la_cuenta(self, api_admin, operativo):
        antes = {c: getattr(operativo, c) for c in ("email", "telefono", "first_name", "last_name", "rol", "estado")}

        api_admin.post(RESTABLECER.format(operativo.pk))

        operativo.refresh_from_db()
        assert {c: getattr(operativo, c) for c in antes} == antes

    def test_no_toca_a_los_otros_usuarios(self, api_admin, operativo):
        otro = crear_usuario(Rol.OPERATIVO)
        version = otro.token_version

        api_admin.post(RESTABLECER.format(operativo.pk))

        otro.refresh_from_db()
        assert otro.check_password(PASSWORD_PRUEBA)
        assert otro.token_version == version
        assert otro.debe_cambiar_password is False

    def test_una_cuenta_eliminada_no_recibe_contrasena(self, api_admin, operativo):
        """HU-23: la contraseña de una cuenta anonimizada queda inutilizable."""
        anonimizar_usuario(operativo)
        operativo.refresh_from_db()
        version = operativo.token_version

        r = api_admin.post(RESTABLECER.format(operativo.pk))

        assert r.status_code == 400
        assert r.data["codigo"] == "datos_invalidos"
        operativo.refresh_from_db()
        assert not operativo.has_usable_password()
        assert operativo.token_version == version


@pytest.mark.django_db
class TestBitacora:
    """Criterio 4 de HU-19: queda en la bitácora, sin la contraseña."""

    def test_registra_quien_la_restablecio_y_a_quien(self, api_admin, admin, operativo):
        api_admin.post(RESTABLECER.format(operativo.pk))

        [evento] = EventoAuditoria.objects.filter(accion="password_restablecido")
        assert evento.usuario_id == admin.pk
        assert evento.resultado == "ok"
        assert evento.detalles == {"restablecido_id": str(operativo.pk)}

    def test_la_contrasena_no_queda_en_la_bitacora_ni_en_el_log(self, api_admin, operativo, caplog):
        with caplog.at_level(logging.INFO, logger="svc.auditoria"):
            temporal = api_admin.post(RESTABLECER.format(operativo.pk)).data["contrasena_temporal"]

        assert temporal not in caplog.text
        for evento in EventoAuditoria.objects.all():
            assert temporal not in str(evento.detalles)
            assert temporal not in evento.user_agent

    def test_si_no_se_pudo_restablecer_no_hay_evento(self, api_admin):
        api_admin.post(RESTABLECER.format(uuid.uuid4()))

        assert not EventoAuditoria.objects.filter(accion="password_restablecido").exists()


@pytest.mark.django_db
class TestPermisosYRutas:
    def test_sin_token_responde_401(self, api_client, operativo):
        r = api_client.post(RESTABLECER.format(operativo.pk))

        assert r.status_code == 401
        assert r.json()["codigo"] == "no_autenticado"

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_un_no_administrador_recibe_403_y_no_cambia_nada(self, operativo, rol):
        version = operativo.token_version

        r = api_de(crear_usuario(rol)).post(RESTABLECER.format(operativo.pk))

        assert r.status_code == 403
        assert r.json()["codigo"] == "sin_permiso"
        operativo.refresh_from_db()
        assert operativo.check_password(PASSWORD_PRUEBA)
        assert operativo.token_version == version
        assert operativo.debe_cambiar_password is False

    def test_un_administrador_con_contrasena_temporal_recibe_403(self, db, llaves, operativo):
        admin_temporal = crear_usuario(Rol.ADMINISTRADOR, debe_cambiar_password=True)

        r = api_de(admin_temporal).post(RESTABLECER.format(operativo.pk))

        assert r.status_code == 403
        assert r.json()["codigo"] == "debe_cambiar_password"
        operativo.refresh_from_db()
        assert operativo.check_password(PASSWORD_PRUEBA)

    def test_un_usuario_que_no_existe_responde_404(self, api_admin):
        r = api_admin.post(RESTABLECER.format(uuid.uuid4()))

        assert r.status_code == 404
        assert r.json()["codigo"] == "no_encontrado"

    def test_un_id_que_no_es_uuid_responde_404(self, api_admin):
        assert api_admin.post(RESTABLECER.format("no-es-un-uuid")).status_code == 404

    @pytest.mark.parametrize("metodo", ["get", "put", "patch", "delete"])
    def test_otro_metodo_distinto_de_post_responde_405(self, api_admin, operativo, metodo):
        r = getattr(api_admin, metodo)(RESTABLECER.format(operativo.pk))

        assert r.status_code == 405
        assert r.json()["codigo"] == "metodo_no_permitido"
        operativo.refresh_from_db()
        assert operativo.check_password(PASSWORD_PRUEBA)
