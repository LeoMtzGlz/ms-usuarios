"""t-16/st-147: Pruebas de HU-16 · búsqueda, filtros, paginación y 403 para no administradores.

Complementan las de st-145 y st-185 (usuarios/tests/test_listar_usuarios.py) con los casos que faltaban:
- Datos: cada fila con los datos de su propia cuenta y `ultimo_acceso` exacto y llenado por un login real.
- Búsqueda y filtros: filtro por administrador, comodines de LIKE, sin duplicados, y cuentas editadas,
  desactivadas o reactivadas por los endpoints de HU-17 y HU-18.
- Paginación: bordes de 20 y 21 usuarios, `next` y `previous` con los filtros, y `page` inválido.
- Solo administradores: tokens inválidos, administrador desactivado y que el 403 no filtre datos.
- Una limitación conocida (búsqueda sin acentos) documentada con xfail(strict=True).
"""

from datetime import datetime

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from comun.roles import Rol
from usuarios.models import Estado
from usuarios.tests.factories import PASSWORD_PRUEBA
from usuarios.tests.helpers_admin import api_de, crear_usuario

URL = "/api/v1/usuarios/"
LOGIN = "/api/v1/auth/login/"


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    """Como en test_listar_usuarios.py: Argon2 es lento a propósito y aquí se crean muchos usuarios."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def admin(db, llaves):
    return crear_usuario(Rol.ADMINISTRADOR, first_name="Zeta", email="zeta.admin@ejemplo.com")


@pytest.fixture
def api_admin(admin):
    return api_de(admin)


@pytest.fixture
def equipo(admin):
    """Cuatro personas con datos distintos en cada campo, además del administrador."""
    return {
        "ana": crear_usuario(
            Rol.OPERATIVO, first_name="Ana", last_name="Blanco", email="ana.blanco@ejemplo.com",
            telefono="+524431110001",
        ),
        "beto": crear_usuario(
            Rol.OPERATIVO, first_name="Beto", last_name="Campos", email="beto.campos@ejemplo.com",
            telefono="+524432220002", estado=Estado.INACTIVO,
        ),
        "carla": crear_usuario(
            Rol.CLIENTE, first_name="Carla", last_name="Blanco", email="carla@otro.org", telefono="+524433330003",
        ),
        "dario": crear_usuario(
            Rol.CLIENTE, first_name="Dario", last_name="Duran", email="dario.duran@ejemplo.com",
            telefono="+524434440004", estado=Estado.PENDIENTE,
        ),
    }


def correos(respuesta):
    return [fila["correo"] for fila in respuesta.json()["results"]]


def crear_varios(cantidad, rol=Rol.CLIENTE, prefijo="persona", **campos):
    return [crear_usuario(rol, email=f"{prefijo}{n:02d}@ejemplo.com", **campos) for n in range(cantidad)]


# --- CA1: qué devuelve --------------------------------------------------------------


@pytest.mark.django_db
class TestDatosDelListado:
    @pytest.mark.parametrize("clave", ["ana", "beto", "carla", "dario"])
    def test_cada_fila_trae_los_datos_de_su_propia_cuenta(self, api_admin, equipo, clave):
        usuario = equipo[clave]

        fila = next(f for f in api_admin.get(URL).json()["results"] if f["id"] == str(usuario.pk))

        assert fila == {
            "id": str(usuario.pk),
            "nombre": usuario.first_name,
            "apellidos": usuario.last_name,
            "correo": usuario.email,
            "telefono": usuario.telefono,
            "rol": usuario.rol,
            "estado": usuario.estado,
            "bloqueada": False,
            "ultimo_acceso": None,
        }

    def test_ultimo_acceso_es_exactamente_la_fecha_del_ultimo_login(self, api_admin, equipo):
        ana = equipo["ana"]
        ana.last_login = datetime.fromisoformat("2026-11-20T15:04:11.123456+00:00")
        ana.save(update_fields=["last_login"])

        fila = next(f for f in api_admin.get(URL).json()["results"] if f["id"] == str(ana.pk))

        assert datetime.fromisoformat(fila["ultimo_acceso"]) == ana.last_login

    def test_un_inicio_de_sesion_real_llena_el_ultimo_acceso(self, api_admin, equipo):
        ana, beto = equipo["ana"], equipo["beto"]

        datos = {"email": ana.email, "password": PASSWORD_PRUEBA}
        assert APIClient().post(LOGIN, datos, format="json").status_code == 200

        ana.refresh_from_db()
        filas = {f["id"]: f for f in api_admin.get(URL).json()["results"]}
        assert ana.last_login is not None
        assert datetime.fromisoformat(filas[str(ana.pk)]["ultimo_acceso"]) == ana.last_login
        assert filas[str(beto.pk)]["ultimo_acceso"] is None  # quien no ha entrado sigue en null

    def test_el_listado_es_solo_de_lectura(self, api_admin, equipo):
        for metodo in ("put", "patch", "delete"):
            respuesta = getattr(api_admin, metodo)(URL, {}, format="json")

            assert respuesta.status_code == 405
            assert respuesta.json()["codigo"] == "metodo_no_permitido"
        assert api_admin.get(URL).json()["count"] == 5


# --- CA2: búsqueda y filtros --------------------------------------------------------


@pytest.mark.django_db
class TestBusquedaYFiltros:
    def test_filtra_por_rol_administrador(self, api_admin, equipo):
        assert correos(api_admin.get(URL, {"rol": "administrador"})) == ["zeta.admin@ejemplo.com"]

    def test_un_usuario_que_coincide_en_varios_campos_aparece_una_sola_vez(self, api_admin, equipo):
        crear_usuario(Rol.CLIENTE, first_name="Nora", last_name="Nora", email="nora@ejemplo.com")

        cuerpo = api_admin.get(URL, {"search": "nora"}).json()

        assert cuerpo["count"] == 1
        assert [f["correo"] for f in cuerpo["results"]] == ["nora@ejemplo.com"]

    def test_los_comodines_de_like_se_buscan_como_texto(self, api_admin, equipo):
        crear_usuario(Rol.CLIENTE, first_name="Cien%", email="cien@ejemplo.com")

        assert correos(api_admin.get(URL, {"search": "%"})) == ["cien@ejemplo.com"]  # no devuelve a todos
        assert correos(api_admin.get(URL, {"search": "_"})) == []
        assert correos(api_admin.get(URL, {"search": "\\"})) == []

    def test_una_busqueda_de_solo_espacios_devuelve_todos(self, api_admin, equipo):
        assert api_admin.get(URL, {"search": "   "}).json()["count"] == 5

    def test_la_busqueda_con_el_acento_escrito_encuentra_al_usuario(self, api_admin, equipo):
        crear_usuario(Rol.CLIENTE, first_name="Luis", last_name="Peña", email="luis.p@ejemplo.com")

        assert correos(api_admin.get(URL, {"search": "Peña"})) == ["luis.p@ejemplo.com"]

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "Limitación conocida: `icontains` de PostgreSQL distingue acentos, así que buscar `pena` no encuentra "
            "a `Peña`. Arreglarlo pide la extensión `unaccent` (migración) y es decisión del equipo. "
            "Cuando se corrija esta prueba pasará (XPASS estricto falla): quita entonces el xfail."
        ),
    )
    def test_la_busqueda_ignora_los_acentos(self, api_admin, equipo):
        crear_usuario(Rol.CLIENTE, first_name="Luis", last_name="Peña", email="luis.p@ejemplo.com")

        assert correos(api_admin.get(URL, {"search": "pena"})) == ["luis.p@ejemplo.com"]

    def test_una_cuenta_editada_se_encuentra_por_su_nombre_nuevo(self, api_admin, equipo):
        # El correo no lleva el nombre: así la búsqueda solo puede coincidir por `first_name`
        olga = crear_usuario(Rol.CLIENTE, first_name="Olga", last_name="Rios", email="u01@ejemplo.com")

        api_admin.patch(f"{URL}{olga.pk}/", {"nombre": "Zoila"}, format="json")  # HU-17

        assert correos(api_admin.get(URL, {"search": "Zoila"})) == ["u01@ejemplo.com"]
        assert correos(api_admin.get(URL, {"search": "Olga"})) == []

    def test_una_cuenta_desactivada_o_reactivada_cambia_de_filtro(self, api_admin, equipo):
        carla = equipo["carla"]

        api_admin.post(f"{URL}{carla.pk}/desactivar/")  # HU-18
        assert correos(api_admin.get(URL, {"estado": "inactivo"})) == ["beto.campos@ejemplo.com", "carla@otro.org"]

        api_admin.post(f"{URL}{carla.pk}/reactivar/")
        assert correos(api_admin.get(URL, {"estado": "inactivo"})) == ["beto.campos@ejemplo.com"]
        assert "carla@otro.org" in correos(api_admin.get(URL, {"estado": "activo"}))


# --- CA3: paginación de 20 en 20 ----------------------------------------------------


@pytest.mark.django_db
class TestPaginacion:
    def test_con_exactamente_20_usuarios_hay_una_sola_pagina(self, api_admin):
        crear_varios(19)  # + el administrador = 20

        cuerpo = api_admin.get(URL).json()

        assert cuerpo["count"] == 20
        assert len(cuerpo["results"]) == 20
        assert cuerpo["next"] is None
        assert cuerpo["previous"] is None

    def test_con_21_usuarios_el_ultimo_queda_en_la_segunda_pagina(self, api_admin):
        crear_varios(20)  # + el administrador = 21

        primera = api_admin.get(URL).json()
        segunda = api_admin.get(URL, {"page": 2}).json()

        assert len(primera["results"]) == 20
        assert primera["next"] is not None
        assert len(segunda["results"]) == 1
        assert segunda["next"] is None

    def test_la_pagina_siguiente_y_la_anterior_conservan_la_busqueda_y_los_filtros(self, api_admin):
        crear_varios(23, Rol.OPERATIVO, prefijo="lupe", first_name="Lupe")
        crear_varios(5, Rol.CLIENTE, prefijo="lupec", first_name="Lupe")  # coinciden en la búsqueda, no en el rol

        primera = api_admin.get(URL, {"search": "lupe", "rol": "operativo"}).json()
        segunda = api_admin.get(primera["next"]).json()
        de_vuelta = api_admin.get(segunda["previous"]).json()

        assert primera["count"] == 23
        assert len(primera["results"]) == 20
        assert len(segunda["results"]) == 3
        assert all(f["rol"] == "operativo" for f in primera["results"] + segunda["results"])
        vistos = [f["correo"] for f in primera["results"] + segunda["results"]]
        assert len(set(vistos)) == 23
        assert [f["correo"] for f in de_vuelta["results"]] == [f["correo"] for f in primera["results"]]

    def test_el_total_cuenta_solo_lo_filtrado(self, api_admin):
        crear_varios(22, Rol.OPERATIVO, prefijo="op")
        crear_varios(3, Rol.CLIENTE, prefijo="cl")

        assert api_admin.get(URL, {"rol": "operativo"}).json()["count"] == 22
        assert api_admin.get(URL, {"rol": "cliente"}).json()["count"] == 3

    @pytest.mark.parametrize("pagina", ["abc", "0", "-1", "1.5"])
    def test_una_pagina_que_no_es_un_numero_valido_responde_404(self, api_admin, equipo, pagina):
        respuesta = api_admin.get(URL, {"page": pagina})

        assert respuesta.status_code == 404
        assert respuesta.json()["codigo"] == "no_encontrado"

    def test_una_pagina_vacia_se_toma_como_la_primera(self, api_admin, equipo):
        respuesta = api_admin.get(URL, {"page": ""})

        assert respuesta.status_code == 200
        assert respuesta.json()["count"] == 5


# --- CA4: solo administradores ------------------------------------------------------


@pytest.mark.django_db
class TestSoloAdministradores:
    @pytest.mark.parametrize("token", ["abc.def.ghi", "Bearer"])
    def test_un_token_manipulado_responde_401_token_invalido(self, api_client, llaves, token):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        respuesta = api_client.get(URL)

        assert respuesta.status_code == 401
        assert respuesta.json()["codigo"] == "token_invalido"

    def test_un_token_de_renovacion_no_sirve_como_token_de_acceso(self, api_client, admin):
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(admin)}")

        respuesta = api_client.get(URL)

        assert respuesta.status_code == 401
        assert respuesta.json()["codigo"] == "token_invalido"

    def test_un_administrador_desactivado_ya_no_puede_consultar(self, api_admin, admin):
        assert api_admin.get(URL).status_code == 200

        admin.cambiar_estado(Estado.INACTIVO)

        respuesta = api_admin.get(URL)
        assert respuesta.status_code == 401
        assert respuesta.json()["codigo"] == "token_invalido"

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_el_403_no_trae_datos_del_listado(self, equipo, rol):
        respuesta = api_de(crear_usuario(rol)).get(URL, {"search": "Ana", "rol": "operativo"})

        assert respuesta.status_code == 403
        assert set(respuesta.json()) == {"codigo", "mensaje", "campos"}
        assert "ana.blanco@ejemplo.com" not in respuesta.content.decode()

    @pytest.mark.parametrize("rol", [Rol.CLIENTE, Rol.OPERATIVO])
    def test_la_autorizacion_va_antes_que_la_validacion_de_los_filtros(self, db, llaves, rol):
        respuesta = api_de(crear_usuario(rol)).get(URL, {"rol": "jefe", "estado": "dormido", "page": "abc"})

        assert respuesta.status_code == 403
        assert respuesta.json()["codigo"] == "sin_permiso"

    def test_el_administrador_si_recibe_el_listado_con_los_mismos_parametros(self, api_admin, equipo):
        assert api_admin.get(URL, {"search": "Ana", "rol": "operativo"}).status_code == 200
