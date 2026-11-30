"""Cliente de vinculación (ST-237): traduce la respuesta del servicio externo al catálogo de errores."""
import logging
import uuid
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.test import override_settings
from rest_framework.exceptions import ValidationError

from comun.errores import EntidadNoEncontrada, EntidadYaVinculada, ServicioExternoNoDisponible
from usuarios.tests.factories import UsuarioFactory
from usuarios.vinculacion import vincular_entidad

URL = "http://externo.test/vincular"
TOKEN = "TOKEN-DE-PRUEBA"
CONF = {"VINCULACION_URL": URL, "VINCULACION_TIMEOUT": 5, "VINCULACION_TOKEN": TOKEN}

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _conf(settings):
    for k, v in CONF.items():
        setattr(settings, k, v)


def _resp(status):
    return MagicMock(status_code=status)


def _llamar(resp=None, efecto=None):
    usuario = UsuarioFactory()
    with patch("usuarios.vinculacion.httpx.post", return_value=resp, side_effect=efecto) as post:
        vincular_entidad(usuario, "chofer", str(uuid.uuid4()))
    return post


def test_manda_el_cuerpo_exacto_con_timeout_y_token():
    usuario = UsuarioFactory()
    ent = uuid.uuid4()
    with patch("usuarios.vinculacion.httpx.post", return_value=_resp(201)) as post:
        vincular_entidad(usuario, "chofer", ent)
    post.assert_called_once_with(
        URL,
        json={"user_id": str(usuario.id), "entidad": {"tipo": "chofer", "id": str(ent)}},
        headers={"Authorization": f"Bearer {TOKEN}"},
        timeout=5,
    )


@override_settings(VINCULACION_TOKEN="")
def test_sin_token_no_manda_authorization():
    post = _llamar(_resp(200))
    assert post.call_args.kwargs["headers"] == {}


@pytest.mark.parametrize("status", [200, 201, 204])
def test_cualquier_2xx_es_exito(status):
    resp = _resp(status)
    resp.json.side_effect = ValueError("no es JSON")
    _llamar(resp)


@pytest.mark.parametrize(
    "status,error", [(404, EntidadNoEncontrada), (409, EntidadYaVinculada), (400, ValidationError)]
)
def test_404_409_400(status, error):
    with pytest.raises(error) as exc:
        _llamar(_resp(status))
    if error is ValidationError:
        assert "vinculacion" in exc.value.detail


@pytest.mark.parametrize(
    "caso",
    [httpx.TimeoutException("t"), httpx.ConnectError("c"), 500, 502, 401, 403, 302],
)
def test_503_para_timeout_conexion_5xx_y_otros_estatus(caso):
    kw = {"efecto": caso} if isinstance(caso, Exception) else {"resp": _resp(caso)}
    with pytest.raises(ServicioExternoNoDisponible):
        _llamar(**kw)


@override_settings(VINCULACION_URL="")
def test_url_vacia_es_503_y_no_llama_al_externo():
    usuario = UsuarioFactory()
    with patch("usuarios.vinculacion.httpx.post") as post, pytest.raises(ServicioExternoNoDisponible):
        vincular_entidad(usuario, "chofer", uuid.uuid4())
    post.assert_not_called()


def test_el_token_no_aparece_en_logs_ni_en_el_mensaje_del_error(caplog):
    caplog.set_level(logging.DEBUG)
    for caso in (httpx.ConnectError(f"fallo {TOKEN}"), 500):
        kw = {"efecto": caso} if isinstance(caso, Exception) else {"resp": _resp(caso)}
        with pytest.raises(ServicioExternoNoDisponible) as exc:
            _llamar(**kw)
        assert TOKEN not in str(exc.value)
    assert TOKEN not in caplog.text


@pytest.mark.parametrize("status", [404, 409])
def test_404_y_409_se_loguean_solo_con_el_estatus(caplog, status):
    caplog.set_level(logging.DEBUG)
    resp = _resp(status)
    resp.text = "CUERPO-SECRETO"
    with pytest.raises((EntidadNoEncontrada, EntidadYaVinculada)):
        _llamar(resp)
    assert f"respondió {status}" in caplog.text
    assert TOKEN not in caplog.text and "CUERPO-SECRETO" not in caplog.text and URL not in caplog.text


def test_url_malformada_es_503():
    with pytest.raises(ServicioExternoNoDisponible):
        _llamar(efecto=httpx.InvalidURL("url mala"))
