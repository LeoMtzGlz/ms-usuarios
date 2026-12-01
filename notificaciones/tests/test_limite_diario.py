"""t-11/st-58: pruebas del límite diario por canal (T-11, lógica de st-57).

Simulan que cada canal ya llegó a su tope del día creando notificaciones ``enviada`` con fecha
de hoy, que es lo que cuenta ``contar_envios_hoy()`` (st-56). Los topes se bajan a TOPE con el
fixture ``settings`` (equivale a cambiar LIMITE_DIARIO_* en el .env) para no crear cientos de filas.
Cada canal tiene su propio CanalFalso, así se comprueba por cuál salió cada notificación.
"""
import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from notificaciones import worker
from notificaciones.models import CanalNotificacion, Notificacion
from notificaciones.services import contar_envios_hoy
from notificaciones.tests.test_worker import (  # noqa: F401  (plantillas es fixture autouse)
    CanalFalso, crear, plantillas,
)

pytestmark = pytest.mark.django_db

CORREO = CanalNotificacion.CORREO
WHATSAPP = CanalNotificacion.WHATSAPP
CONSOLA = CanalNotificacion.CONSOLA
TOPE = 2
AVISO_CORREO = "Límite diario de correo alcanzado"


@pytest.fixture(autouse=True)
def topes_bajos(settings):
    settings.LIMITE_DIARIO_CORREO = TOPE
    settings.LIMITE_DIARIO_WHATSAPP = TOPE


@pytest.fixture(autouse=True)
def sin_avisos_previos():
    """Los avisos ya dados viven en memoria del módulo: cada prueba empieza sin ninguno."""
    worker._avisos_de_limite.clear()
    yield
    worker._avisos_de_limite.clear()


@pytest.fixture
def canales():
    return {CORREO: CanalFalso(), WHATSAPP: CanalFalso(), CONSOLA: CanalFalso()}


@pytest.fixture
def log_worker(caplog, monkeypatch):
    """caplog solo ve el logger ``svc`` si propaga (en settings tiene propagate=False)."""
    monkeypatch.setattr(logging.getLogger("svc"), "propagate", True)
    caplog.set_level(logging.INFO, logger="svc.notificaciones")
    return caplog


def ciclo(canales, tamano=worker.TAMANO_LOTE):
    return worker.procesar_lote(tamano=tamano, obtener_canal=lambda nombre: canales[nombre])


def llenar_cupo(usuario, canal, cuantas=TOPE):
    """Simula ``cuantas`` notificaciones ya enviadas hoy por ``canal``."""
    for _ in range(cuantas):
        crear(usuario, canal=canal, estado=Notificacion.ESTADO_ENVIADA, contexto={})


def pasar_al_dia_siguiente():
    """Los envíos de hoy pasan a ayer: el conteo de st-56 vuelve a empezar."""
    ayer = timezone.now() - timedelta(days=1)
    Notificacion.objects.filter(estado=Notificacion.ESTADO_ENVIADA).update(actualizado_en=ayer)


def avisos_de_correo(caplog):
    return [r for r in caplog.records if r.levelno == logging.WARNING and AVISO_CORREO in r.getMessage()]


# --- WhatsApp ---------------------------------------------------------------------------------

def test_whatsapp_con_cupo_sale_por_whatsapp(usuario, canales):
    llenar_cupo(usuario, WHATSAPP, TOPE - 1)
    noti = crear(usuario, canal=WHATSAPP)

    resultado = ciclo(canales)

    noti.refresh_from_db()
    assert resultado.enviadas == 1
    assert (noti.canal, noti.estado) == (WHATSAPP, Notificacion.ESTADO_ENVIADA)
    assert canales[WHATSAPP].enviados == [(usuario.telefono, worker.ASUNTO_POR_DEFECTO, "Tu código es 123456")]
    assert canales[CORREO].enviados == []


def test_whatsapp_al_limite_manda_el_codigo_por_correo(usuario, canales):
    llenar_cupo(usuario, WHATSAPP)
    noti = crear(usuario, canal=WHATSAPP)

    resultado = ciclo(canales)

    noti.refresh_from_db()
    assert (resultado.enviadas, resultado.pospuestas) == (1, 0)
    assert (noti.canal, noti.estado, noti.intentos) == (CORREO, Notificacion.ESTADO_ENVIADA, 0)
    assert canales[WHATSAPP].enviados == []
    assert canales[CORREO].enviados == [(usuario.email, worker.ASUNTO_POR_DEFECTO, "Tu código es 123456")]


def test_el_envio_desviado_cuenta_para_el_limite_del_correo(usuario, canales):
    llenar_cupo(usuario, WHATSAPP)
    crear(usuario, canal=WHATSAPP)

    ciclo(canales)

    assert contar_envios_hoy(CORREO) == 1
    assert contar_envios_hoy(WHATSAPP) == TOPE


def test_whatsapp_llega_al_limite_a_mitad_del_lote(usuario, canales, log_worker):
    """Al iniciar el lote quedaba un lugar: la primera sale por WhatsApp y la segunda por correo."""
    llenar_cupo(usuario, WHATSAPP, TOPE - 1)
    primera = crear(usuario, canal=WHATSAPP)
    segunda = crear(usuario, canal=WHATSAPP)

    resultado = ciclo(canales)

    primera.refresh_from_db()
    segunda.refresh_from_db()
    assert resultado.enviadas == 2
    assert (primera.canal, segunda.canal) == (WHATSAPP, CORREO)
    assert len(canales[WHATSAPP].enviados) == len(canales[CORREO].enviados) == 1
    assert f"la notificación {segunda.pk} sale por correo" in log_worker.text


# --- Correo -----------------------------------------------------------------------------------

def test_correo_con_cupo_sale(usuario, canales):
    llenar_cupo(usuario, CORREO, TOPE - 1)
    noti = crear(usuario, canal=CORREO)

    assert ciclo(canales).enviadas == 1
    noti.refresh_from_db()
    assert noti.estado == Notificacion.ESTADO_ENVIADA


def test_correo_al_limite_espera_sin_gastar_intentos(usuario, canales):
    llenar_cupo(usuario, CORREO)
    noti = crear(usuario, canal=CORREO)
    creado_en = noti.creado_en

    resultado = ciclo(canales)

    noti.refresh_from_db()
    assert resultado.total == 0  # el lote ni la toma: el correo está en espera
    assert (noti.estado, noti.intentos, noti.canal) == (Notificacion.ESTADO_PENDIENTE, 0, CORREO)
    assert noti.creado_en == creado_en  # conserva su lugar en la fila
    assert noti.contexto == {"codigo": "123456"}  # el código sigue ahí para enviarlo después
    assert noti.error == ""
    assert canales[CORREO].enviados == []


def test_correo_llega_al_limite_a_mitad_del_lote(usuario, canales):
    """Al iniciar el lote quedaba un lugar: antes_de_enviar() pospone la segunda."""
    llenar_cupo(usuario, CORREO, TOPE - 1)
    primera = crear(usuario, canal=CORREO)
    segunda = crear(usuario, canal=CORREO)

    resultado = ciclo(canales)

    primera.refresh_from_db()
    segunda.refresh_from_db()
    assert (resultado.enviadas, resultado.pospuestas) == (1, 1)
    assert primera.estado == Notificacion.ESTADO_ENVIADA
    assert (segunda.estado, segunda.intentos) == (Notificacion.ESTADO_PENDIENTE, 0)
    assert len(canales[CORREO].enviados) == 1


def test_correo_al_limite_registra_una_advertencia_por_dia(usuario, canales, log_worker):
    llenar_cupo(usuario, CORREO)
    crear(usuario, canal=CORREO)

    for _ in range(3):  # tres ciclos de 5 s
        ciclo(canales)

    assert len(avisos_de_correo(log_worker)) == 1


def test_correo_al_limite_no_frena_a_los_otros_canales(usuario, canales):
    llenar_cupo(usuario, CORREO)
    correo = crear(usuario, canal=CORREO)
    whatsapp = crear(usuario, canal=WHATSAPP)
    consola = crear(usuario, canal=CONSOLA)

    resultado = ciclo(canales)

    for noti in (correo, whatsapp, consola):
        noti.refresh_from_db()
    assert resultado.enviadas == 2
    assert correo.estado == Notificacion.ESTADO_PENDIENTE
    assert (whatsapp.canal, whatsapp.estado) == (WHATSAPP, Notificacion.ESTADO_ENVIADA)
    assert consola.estado == Notificacion.ESTADO_ENVIADA


def test_los_correos_en_espera_no_ocupan_el_lote(usuario, canales):
    """Tres correos más viejos en espera y un lote de 2: aun así sale la de WhatsApp."""
    llenar_cupo(usuario, CORREO)
    for _ in range(3):
        crear(usuario, canal=CORREO)
    whatsapp = crear(usuario, canal=WHATSAPP)

    resultado = ciclo(canales, tamano=2)

    whatsapp.refresh_from_db()
    assert (resultado.enviadas, resultado.pospuestas) == (1, 0)
    assert whatsapp.estado == Notificacion.ESTADO_ENVIADA
    assert Notificacion.objects.filter(canal=CORREO, estado=Notificacion.ESTADO_PENDIENTE).count() == 3


# --- Los dos canales al límite -----------------------------------------------------------------

def test_whatsapp_y_correo_al_limite_esperan_los_dos(usuario, canales, log_worker):
    llenar_cupo(usuario, CORREO)
    llenar_cupo(usuario, WHATSAPP)
    whatsapp = crear(usuario, canal=WHATSAPP)
    correo = crear(usuario, canal=CORREO)

    resultado = ciclo(canales)

    whatsapp.refresh_from_db()
    correo.refresh_from_db()
    assert resultado.total == 0
    assert (whatsapp.canal, whatsapp.estado, whatsapp.intentos) == (WHATSAPP, Notificacion.ESTADO_PENDIENTE, 0)
    assert (correo.estado, correo.intentos) == (Notificacion.ESTADO_PENDIENTE, 0)
    assert canales[WHATSAPP].enviados == canales[CORREO].enviados == []
    assert len(avisos_de_correo(log_worker)) == 1


def test_whatsapp_espera_si_el_correo_se_llena_a_mitad_del_lote(usuario, canales):
    """WhatsApp ya está lleno y al correo le queda un lugar: la primera se desvía, la segunda espera."""
    llenar_cupo(usuario, WHATSAPP)
    llenar_cupo(usuario, CORREO, TOPE - 1)
    primera = crear(usuario, canal=WHATSAPP)
    segunda = crear(usuario, canal=WHATSAPP)

    resultado = ciclo(canales)

    primera.refresh_from_db()
    segunda.refresh_from_db()
    assert (resultado.enviadas, resultado.pospuestas) == (1, 1)
    assert (primera.canal, primera.estado) == (CORREO, Notificacion.ESTADO_ENVIADA)
    assert (segunda.canal, segunda.estado) == (WHATSAPP, Notificacion.ESTADO_PENDIENTE)
    assert canales[WHATSAPP].enviados == []


# --- Consola ----------------------------------------------------------------------------------

def test_consola_no_tiene_limite(usuario, canales, settings):
    settings.LIMITE_DIARIO_CORREO = 0
    settings.LIMITE_DIARIO_WHATSAPP = 0
    llenar_cupo(usuario, CONSOLA, 5)
    noti = crear(usuario, canal=CONSOLA)

    assert ciclo(canales).enviadas == 1
    noti.refresh_from_db()
    assert noti.estado == Notificacion.ESTADO_ENVIADA


# --- Día siguiente ----------------------------------------------------------------------------

def test_los_envios_de_ayer_no_cuentan(usuario, canales):
    llenar_cupo(usuario, CORREO)
    llenar_cupo(usuario, WHATSAPP)
    pasar_al_dia_siguiente()
    correo = crear(usuario, canal=CORREO)
    whatsapp = crear(usuario, canal=WHATSAPP)

    assert ciclo(canales).enviadas == 2
    whatsapp.refresh_from_db()
    assert whatsapp.canal == WHATSAPP
    assert len(canales[CORREO].enviados) == len(canales[WHATSAPP].enviados) == 1
    correo.refresh_from_db()
    assert correo.estado == Notificacion.ESTADO_ENVIADA


def test_la_que_espero_sale_al_dia_siguiente(usuario, canales):
    llenar_cupo(usuario, CORREO)
    noti = crear(usuario, canal=CORREO)
    assert ciclo(canales).total == 0

    pasar_al_dia_siguiente()

    assert ciclo(canales).enviadas == 1
    noti.refresh_from_db()
    assert (noti.estado, noti.intentos) == (Notificacion.ESTADO_ENVIADA, 0)


def test_codigo_vencido_mientras_esperaba_no_se_reenvia(usuario, canales):
    llenar_cupo(usuario, CORREO)
    noti = crear(usuario, canal=CORREO, contexto={"codigo": "123456", "minutos": 10})
    assert ciclo(canales).total == 0

    pasar_al_dia_siguiente()
    Notificacion.objects.filter(pk=noti.pk).update(creado_en=timezone.now() - timedelta(days=1))

    assert ciclo(canales).fallidas == 1
    noti.refresh_from_db()
    assert (noti.estado, noti.contexto) == (Notificacion.ESTADO_FALLIDA, {})
    assert canales[CORREO].enviados == []
