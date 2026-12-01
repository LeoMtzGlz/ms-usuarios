"""HU-33 / ST-220: login con Google con la verificación simulada, escenarios de cuenta nueva y existente.

test_login_google.py (ST-219) prueba el contrato del endpoint y la verificación real de la firma.
Aquí se simula la respuesta de Google (mock de verify_oauth2_token) y se recorre cada escenario
completo por la API: lo que se guarda, lo que se puede hacer después con los tokens y lo que no
se rompe en el resto del sistema (login con contraseña, HU-12, HU-22, HU-28, 2FA, eliminar cuenta).
"""
from unittest import mock

import pytest
from django.core.cache import cache
from rest_framework_simplejwt.tokens import AccessToken

from comun.models import EventoAuditoria
from comun.roles import Rol
from notificaciones.models import Notificacion
from usuarios.models import Canal, Dispositivo2FA, Estado, RegistroAcceso, Usuario
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/google/"
URL_LOGIN = "/api/v1/auth/login/"
URL_ACCESOS = "/api/v1/auth/accesos/"
CLIENT_ID = "123456789012-prueba.apps.googleusercontent.com"
VERIFICAR = "usuarios.login_google.id_token.verify_oauth2_token"
CORREO = "maria.google@gmail.com"
UA_WINDOWS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
UA_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)


@pytest.fixture(autouse=True)
def google_configurado(settings, llaves):
    settings.GOOGLE_CLIENT_ID = CLIENT_ID
    cache.clear()
    yield
    cache.clear()


def datos_google(**cambios):
    datos = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "110169484474386276334",
        "email": CORREO,
        "email_verified": True,
        "given_name": "María",
        "family_name": "Hernández",
    }
    datos.update(cambios)
    return datos


def entrar_con_google(api_client, info=None, **extra):
    """Simula que Google acepta el token y devuelve `info`."""
    with mock.patch(VERIFICAR, return_value=info or datos_google()):
        return api_client.post(URL, {"id_token": "token-simulado"}, format="json", **extra)


def con_token(api_client, access):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


# --- Cuenta nueva ---------------------------------------------------------------------------

def test_cuenta_nueva_puede_usar_el_sistema_con_el_token_de_google(api_client):
    cuerpo = entrar_con_google(api_client).json()
    con_token(api_client, cuerpo["access"])

    assert cuerpo["cuenta_nueva"] is True
    assert cuerpo["usuario"]["rol"] == Rol.CLIENTE
    assert api_client.get(URL_ACCESOS).status_code == 200


def test_cuenta_nueva_no_queda_obligada_a_cambiar_contrasena(api_client):
    cuerpo = entrar_con_google(api_client).json()

    assert AccessToken(cuerpo["access"])["debe_cambiar_password"] is False
    assert Usuario.objects.get(email=CORREO).debe_cambiar_password is False


def test_cuenta_nueva_guarda_el_correo_en_minusculas_y_sin_espacios(api_client):
    entrar_con_google(api_client, datos_google(email="  Maria.Google@Gmail.COM "))

    assert Usuario.objects.filter(email=CORREO).count() == 1


def test_cuenta_nueva_sin_telefono_prefiere_el_correo(api_client):
    entrar_con_google(api_client)

    usuario = Usuario.objects.get(email=CORREO)
    assert not usuario.telefono
    assert usuario.canal_preferido == Canal.CORREO


def test_nombre_muy_largo_se_recorta_sin_romper_el_alta(api_client):
    respuesta = entrar_con_google(api_client, datos_google(given_name="N" * 400, family_name="A" * 400))

    assert respuesta.status_code == 200
    usuario = Usuario.objects.get(email=CORREO)
    assert len(usuario.first_name) == 150 and len(usuario.last_name) == 150


def test_cuenta_nueva_deja_acceso_y_evento_de_auditoria(api_client):
    entrar_con_google(api_client)

    usuario = Usuario.objects.get(email=CORREO)
    assert RegistroAcceso.objects.filter(usuario=usuario, exitoso=True).count() == 1
    assert EventoAuditoria.objects.filter(usuario=usuario, accion="cuenta_creada_con_google").count() == 1


def test_primer_inicio_de_sesion_no_manda_alerta_de_dispositivo_nuevo(api_client):
    entrar_con_google(api_client, HTTP_USER_AGENT=UA_WINDOWS)

    assert not Notificacion.objects.filter(destinatario__email=CORREO, plantilla="dispositivo_nuevo").exists()


def test_entrar_dos_veces_no_duplica_la_cuenta(api_client):
    primera = entrar_con_google(api_client).json()
    segunda = entrar_con_google(api_client).json()

    assert primera["cuenta_nueva"] is True and segunda["cuenta_nueva"] is False
    assert Usuario.objects.filter(email=CORREO).count() == 1
    assert primera["usuario"]["id"] == segunda["usuario"]["id"]


def test_cuenta_de_google_no_puede_iniciar_sesion_con_contrasena(api_client):
    entrar_con_google(api_client)

    for password in (PASSWORD_PRUEBA, "", "cualquiera"):
        respuesta = api_client.post(URL_LOGIN, {"email": CORREO, "password": password}, format="json")
        assert respuesta.status_code in (400, 401)


def test_correo_de_una_cuenta_anonimizada_crea_una_cuenta_nueva(api_client):
    """Al eliminar una cuenta su correo se anonimiza: el mismo correo de Google queda libre."""
    from usuarios.anonimizacion import anonimizar_usuario

    antes = entrar_con_google(api_client).json()
    anonimizar_usuario(Usuario.objects.get(email=CORREO))
    despues = entrar_con_google(api_client).json()

    assert despues["cuenta_nueva"] is True
    assert despues["usuario"]["id"] != antes["usuario"]["id"]


# --- Cuenta existente -----------------------------------------------------------------------

def test_correo_existente_con_otras_mayusculas_se_vincula(api_client):
    existente = UsuarioFactory(email=CORREO)
    cuerpo = entrar_con_google(api_client, datos_google(email="MARIA.GOOGLE@gmail.com")).json()

    assert cuerpo["cuenta_nueva"] is False
    assert cuerpo["usuario"]["id"] == str(existente.id)
    assert Usuario.objects.filter(email__iexact=CORREO).count() == 1


@pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO, Rol.ADMINISTRADOR])
def test_cada_rol_conserva_su_rol_al_entrar_con_google(api_client, rol):
    UsuarioFactory(email=CORREO, rol=rol)
    cuerpo = entrar_con_google(api_client).json()

    assert cuerpo["usuario"]["rol"] == rol


def test_cuenta_existente_conserva_nombre_y_telefono(api_client):
    existente = UsuarioFactory(email=CORREO, first_name="Ana", last_name="López", telefono="+524431000001")
    entrar_con_google(api_client)

    existente.refresh_from_db()
    assert (existente.first_name, existente.last_name, existente.telefono) == ("Ana", "López", "+524431000001")


def test_cuenta_existente_sigue_entrando_con_su_contrasena(api_client):
    UsuarioFactory(email=CORREO)
    entrar_con_google(api_client)

    respuesta = api_client.post(URL_LOGIN, {"email": CORREO, "password": PASSWORD_PRUEBA}, format="json")

    assert respuesta.status_code == 200 and "access" in respuesta.json()


def test_google_no_se_salta_la_contrasena_temporal(api_client):
    """HU-12: con contraseña temporal solo se puede cambiarla, también si se entró con Google."""
    UsuarioFactory(email=CORREO, debe_cambiar_password=True)
    cuerpo = entrar_con_google(api_client).json()
    con_token(api_client, cuerpo["access"])
    respuesta = api_client.get(URL_ACCESOS)

    assert AccessToken(cuerpo["access"])["debe_cambiar_password"] is True
    assert respuesta.status_code == 403 and respuesta.json()["codigo"] == "debe_cambiar_password"


def test_dispositivo_nuevo_avisa_tambien_al_entrar_con_google(api_client):
    usuario = UsuarioFactory(email=CORREO)
    api_client.post(
        URL_LOGIN, {"email": CORREO, "password": PASSWORD_PRUEBA}, format="json", HTTP_USER_AGENT=UA_WINDOWS
    )
    entrar_con_google(api_client, HTTP_USER_AGENT=UA_ANDROID)

    assert Notificacion.objects.filter(destinatario=usuario, plantilla="dispositivo_nuevo").count() == 1


def test_dispositivo_conocido_no_vuelve_a_avisar(api_client):
    usuario = UsuarioFactory(email=CORREO)
    api_client.post(
        URL_LOGIN, {"email": CORREO, "password": PASSWORD_PRUEBA}, format="json", HTTP_USER_AGENT=UA_WINDOWS
    )
    entrar_con_google(api_client, HTTP_USER_AGENT=UA_WINDOWS)

    assert not Notificacion.objects.filter(destinatario=usuario, plantilla="dispositivo_nuevo").exists()


def test_cuenta_existente_con_2fa_no_recibe_jwt_hasta_el_segundo_paso(api_client):
    usuario = UsuarioFactory(email=CORREO)
    Dispositivo2FA.objects.create(usuario=usuario, secreto_cifrado="x", confirmado=True)
    cuerpo = entrar_con_google(api_client).json()

    assert cuerpo["requiere_2fa"] is True
    assert "access" not in cuerpo and "refresh" not in cuerpo
    assert not RegistroAcceso.objects.filter(usuario=usuario, exitoso=True).exists()


def test_cuenta_inactiva_o_anonimizada_no_recibe_tokens(api_client):
    usuario = UsuarioFactory(email=CORREO)
    usuario.cambiar_estado(Estado.INACTIVO)
    respuesta = entrar_con_google(api_client)

    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "cuenta_inactiva"
    assert "access" not in respuesta.json()


def test_cerrar_sesion_en_todos_los_dispositivos_no_impide_volver_a_entrar_con_google(api_client):
    UsuarioFactory(email=CORREO)
    viejo = entrar_con_google(api_client).json()
    con_token(api_client, viejo["access"])
    assert api_client.post("/api/v1/auth/logout-todo/", {}, format="json").status_code in (200, 204)
    api_client.credentials()

    nuevo = entrar_con_google(api_client)

    assert nuevo.status_code == 200
    assert nuevo.json()["refresh"] != viejo["refresh"]
    renovar = api_client.post("/api/v1/auth/token/renovar/", {"refresh": viejo["refresh"]}, format="json")
    assert renovar.status_code == 401


# --- Respuestas del simulador de Google ------------------------------------------------------

def test_un_correo_no_verificado_por_google_no_crea_ni_toca_cuentas(api_client):
    existente = UsuarioFactory(email=CORREO)
    antes = existente.password
    respuesta = entrar_con_google(api_client, datos_google(email_verified=False))

    existente.refresh_from_db()
    assert respuesta.status_code == 401
    assert existente.password == antes
    assert Usuario.objects.filter(email__iexact=CORREO).count() == 1


def test_un_token_rechazado_no_crea_cuenta(api_client):
    with mock.patch(VERIFICAR, side_effect=ValueError("Token expired")):
        respuesta = api_client.post(URL, {"id_token": "vencido"}, format="json")

    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "token_google_invalido"
    assert not Usuario.objects.filter(email=CORREO).exists()


def test_los_errores_no_revelan_si_la_cuenta_existe(api_client):
    UsuarioFactory(email=CORREO)
    with mock.patch(VERIFICAR, side_effect=ValueError("Wrong number of segments")):
        con_cuenta = api_client.post(URL, {"id_token": "malo"}, format="json")
    Usuario.objects.all().delete()
    with mock.patch(VERIFICAR, side_effect=ValueError("Wrong number of segments")):
        sin_cuenta = api_client.post(URL, {"id_token": "malo"}, format="json")

    assert con_cuenta.status_code == sin_cuenta.status_code == 401
    assert con_cuenta.json() == sin_cuenta.json()


def test_el_endpoint_de_google_tiene_el_mismo_limite_que_el_login(api_client):
    codigos = []
    for _ in range(11):
        with mock.patch(VERIFICAR, side_effect=ValueError("malo")):
            codigos.append(api_client.post(URL, {"id_token": "malo"}, format="json").status_code)

    assert codigos[:10] == [401] * 10
    assert codigos[10] == 429