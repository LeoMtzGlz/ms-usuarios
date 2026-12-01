"""Cadena de respaldo de armar_mensaje: mapa de correo -> .txt -> contexto["texto"] -> error."""
import pytest
from django.template import TemplateDoesNotExist
from django.test import override_settings

from notificaciones import worker
from notificaciones.models import Notificacion
from notificaciones.worker import armar_mensaje

PLANTILLAS_PRUEBA = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "OPTIONS": {
        "loaders": [("django.template.loaders.locmem.Loader", {
            "notificaciones/prueba.txt": "Tu código es {{ codigo }}",
        })],
    },
}]


def noti(plantilla, contexto):
    return Notificacion(plantilla=plantilla, contexto=contexto)


def test_plantilla_del_mapa_devuelve_texto_y_html():
    asunto, texto, html = armar_mensaje(noti("cuenta_creada", {"nombre": "Ana", "correo": "a@x.com"}))
    assert "<html" in html
    assert texto


def test_alias_password_cambiada_usa_cambio_password():
    contexto = {"nombre": "Ana", "fecha": "hoy"}
    assert armar_mensaje(noti("password_cambiada", contexto)) == armar_mensaje(noti("cambio_password", contexto))


def test_txt_sin_entrada_en_el_mapa_devuelve_html_none():
    contexto = {"nombre": "Ana", "fecha": "hoy", "asunto": "Se desactivó la verificación en dos pasos"}
    asunto, texto, html = armar_mensaje(noti("2fa_desactivado", contexto))
    assert asunto == contexto["asunto"]
    assert "Hola Ana" in texto
    assert html is None


def test_txt_sin_asunto_usa_el_asunto_por_defecto():
    with override_settings(TEMPLATES=PLANTILLAS_PRUEBA):
        asunto, texto, html = armar_mensaje(noti("prueba", {"codigo": "1"}))
    assert asunto == worker.ASUNTO_POR_DEFECTO
    assert html is None


def test_respaldo_usa_contexto_texto():
    assert armar_mensaje(noti("inexistente", {"texto": "Hola"})) == ("Aviso de tu cuenta", "Hola", None)


def test_sin_plantilla_ni_texto_falla_sin_filtrar_el_codigo():
    with pytest.raises(TemplateDoesNotExist) as excinfo:
        armar_mensaje(noti("inexistente", {"codigo": "123456"}))
    assert "123456" not in str(excinfo.value)


def test_activacion_muestra_los_minutos_que_pasa_el_llamador():
    _, texto, html = armar_mensaje(noti("codigo_activacion", {"codigo": "123456", "nombre": "Ana", "minutos": 7}))
    assert "7 minutos" in texto and "7 minutos" in html
    assert "15 minutos" not in texto and "15 minutos" not in html
