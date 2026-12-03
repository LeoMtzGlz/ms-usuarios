"""ST-237: el alta de usuarios vincula la cuenta con el servicio externo dentro de su transacción."""
import uuid
from unittest.mock import MagicMock, patch

import pytest

from rest_framework.exceptions import ValidationError

from comun.errores import EntidadNoEncontrada, EntidadYaVinculada, ServicioExternoNoDisponible
from notificaciones.models import Notificacion
from usuarios.models import Usuario
from usuarios.tests.test_alta_usuario import admin, cliente_admin, datos_validos  # noqa: F401

pytestmark = pytest.mark.django_db

URL = "/api/v1/usuarios/"
VINCULAR = "usuarios.views_admin.vincular_entidad"
ENTIDAD_ID = str(uuid.uuid4())
VINCULACION = {"tipo_entidad": "chofer", "entidad_id": ENTIDAD_ID}


@pytest.fixture(autouse=True)
def _conf(settings):
    settings.VINCULACION_URL = "http://externo.test/vincular"
    settings.VINCULACION_TIMEOUT = 5
    settings.VINCULACION_TOKEN = "TOKEN-DE-PRUEBA"


def _alta(cliente, **cambios):
    return cliente.post(URL, datos_validos(**cambios), format="json")


def test_sin_vinculacion_no_llama_al_externo(cliente_admin):  # noqa: F811
    with patch(VINCULAR) as vincular:
        assert _alta(cliente_admin).status_code == 201
    vincular.assert_not_called()


def test_vinculacion_null_es_como_omitirla(cliente_admin):  # noqa: F811
    with patch(VINCULAR) as vincular:
        assert _alta(cliente_admin, vinculacion=None).status_code == 201
    vincular.assert_not_called()


def test_con_vinculacion_valida_responde_201_y_llama_con_usuario_tipo_y_entidad(cliente_admin):  # noqa: F811
    with patch(VINCULAR) as vincular:
        respuesta = _alta(cliente_admin, vinculacion=VINCULACION)
    assert respuesta.status_code == 201
    usuario = Usuario.objects.get(email=datos_validos()["correo"])
    (u, tipo, entidad), _ = vincular.call_args
    assert (u.pk, tipo, str(entidad)) == (usuario.pk, "chofer", ENTIDAD_ID)


@pytest.mark.parametrize(
    "error, estatus",
    [(EntidadNoEncontrada, 404), (EntidadYaVinculada, 409), (ServicioExternoNoDisponible, 503)],
)
def test_si_el_externo_falla_no_queda_usuario_ni_notificacion(cliente_admin, error, estatus):  # noqa: F811
    with patch(VINCULAR, side_effect=error()):
        respuesta = _alta(cliente_admin, vinculacion=VINCULACION)
    assert respuesta.status_code == estatus
    assert respuesta.json()["codigo"] == error.default_code
    assert not Usuario.objects.filter(email=datos_validos()["correo"]).exists()
    assert not Notificacion.objects.exists()


def test_si_el_externo_responde_400_es_datos_invalidos_y_no_queda_nada(cliente_admin):  # noqa: F811
    error = ValidationError({"vinculacion": ["El servicio externo rechazó los datos de la entidad."]})
    with patch(VINCULAR, side_effect=error):
        respuesta = _alta(cliente_admin, vinculacion=VINCULACION)
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "datos_invalidos"
    assert not Usuario.objects.filter(email=datos_validos()["correo"]).exists()
    assert not Notificacion.objects.exists()


@pytest.mark.parametrize(
    "vinculacion",
    [
        {},
        "texto",
        {"tipo_entidad": "", "entidad_id": ENTIDAD_ID},
        {"tipo_entidad": "chofer", "entidad_id": "no-es-uuid"},
    ],
)
def test_vinculacion_invalida_responde_400_sin_llamar_al_externo(cliente_admin, vinculacion):  # noqa: F811
    with patch(VINCULAR) as vincular:
        respuesta = _alta(cliente_admin, vinculacion=vinculacion)
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "datos_invalidos"
    vincular.assert_not_called()
    assert not Usuario.objects.filter(email=datos_validos()["correo"]).exists()


def test_extremo_a_extremo_con_httpx_simulado(cliente_admin):  # noqa: F811
    with patch("usuarios.vinculacion.httpx.post", return_value=MagicMock(status_code=200)) as post:
        respuesta = _alta(cliente_admin, vinculacion=VINCULACION)
    assert respuesta.status_code == 201
    usuario = Usuario.objects.get(email=datos_validos()["correo"])
    assert post.call_args.kwargs["json"] == {
        "user_id": str(usuario.id),
        "entidad": {"tipo": "chofer", "id": ENTIDAD_ID},
    }


def test_si_algo_local_falla_tras_vincular_no_queda_usuario_ni_notificacion(cliente_admin):  # noqa: F811
    # Vinculación huérfana (ST-237, limitaciones): el externo ya vinculó, pero el alta local se revierte
    with patch(VINCULAR) as vincular, patch(
        "usuarios.views_admin.notificar", side_effect=RuntimeError("fallo local")
    ):
        respuesta = _alta(cliente_admin, vinculacion=VINCULACION)
    assert respuesta.status_code == 500
    vincular.assert_called_once()
    assert not Usuario.objects.filter(email=datos_validos()["correo"]).exists()
    assert not Notificacion.objects.exists()
