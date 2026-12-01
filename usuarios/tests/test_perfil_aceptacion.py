"""HU-21 / ST-165: pruebas de aceptación "Consultar y editar mi perfil".

Cubre los tres casos de la subtarea usando solo la API pública, como lo haría
el usuario: edición correcta, dato duplicado y que el contacto no cambie sin
confirmar el código. El detalle técnico de ST-163 y ST-164 (expiración,
intentos, throttling, worker) sigue en ``test_perfil.py`` y
``test_cambio_contacto.py``.
"""

import pytest
from django.core.cache import cache
from django.core.management import call_command

from notificaciones.models import Notificacion
from usuarios.models import Canal, CodigoVerificacion, Proposito
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory
from usuarios.tests.helpers_admin import api_de


PERFIL = "/api/v1/auth/perfil/"
SOLICITAR = "/api/v1/auth/perfil/contacto/solicitar/"
CONFIRMAR = "/api/v1/auth/perfil/contacto/confirmar/"

CORREO_ACTUAL = "actual@ejemplo.com"
TELEFONO_ACTUAL = "+524431234567"
MENSAJE_DUPLICADO = "Este dato ya está registrado en otra cuenta."

# (tipo, valor como lo escribe el usuario, valor normalizado, campo del modelo)
CAMBIOS_VALIDOS = [
    ("correo", "Nuevo@Ejemplo.com", "nuevo@ejemplo.com", "email"),
    ("telefono", "443 111 2233", "+524431112233", "telefono"),
]


@pytest.fixture(autouse=True)
def limpiar_limite_de_solicitudes(db):
    """Aísla el límite por cuenta del endpoint de solicitud entre pruebas."""
    call_command("createcachetable", verbosity=0)
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def usuario(db, llaves):
    return UsuarioFactory(
        first_name="Ana",
        last_name="López",
        email=CORREO_ACTUAL,
        telefono=TELEFONO_ACTUAL,
        email_verificado=True,
        telefono_verificado=True,
        canal_preferido=Canal.CORREO,
    )


def solicitar_cambio(usuario, tipo, valor):
    return api_de(usuario).post(
        SOLICITAR,
        {"tipo": tipo, "valor": valor, "password": PASSWORD_PRUEBA},
        format="json",
    )


def confirmar_cambio(usuario, tipo, valor, codigo):
    return api_de(usuario).post(
        CONFIRMAR,
        {"tipo": tipo, "valor": valor, "codigo": codigo},
        format="json",
    )


def ultimo_codigo(usuario):
    return Notificacion.objects.filter(destinatario=usuario).latest("id").contexto["codigo"]


def contacto_en_perfil(usuario):
    """Correo y teléfono tal como los ve el usuario en GET /perfil/."""
    respuesta = api_de(usuario).get(PERFIL)
    assert respuesta.status_code == 200
    return respuesta.data["correo"], respuesta.data["telefono"]


@pytest.mark.django_db
class TestEdicionCorrecta:
    def test_edita_nombre_apellidos_y_canal_y_get_lo_refleja(self, usuario):
        respuesta = api_de(usuario).patch(
            PERFIL,
            {
                "nombre": "María Fernanda",
                "apellidos": "Pérez Soto",
                "canal_preferido": Canal.WHATSAPP,
            },
            format="json",
        )

        assert respuesta.status_code == 200
        assert respuesta.data["nombre"] == "María Fernanda"
        assert respuesta.data["apellidos"] == "Pérez Soto"
        assert respuesta.data["canal_preferido"] == Canal.WHATSAPP

        perfil = api_de(usuario).get(PERFIL).data
        assert perfil["nombre"] == "María Fernanda"
        assert perfil["apellidos"] == "Pérez Soto"
        assert perfil["canal_preferido"] == Canal.WHATSAPP
        assert (perfil["correo"], perfil["telefono"]) == (CORREO_ACTUAL, TELEFONO_ACTUAL)

    @pytest.mark.parametrize(
        ("tipo", "valor_solicitado", "valor_normalizado", "campo"),
        CAMBIOS_VALIDOS,
    )
    def test_contacto_nuevo_se_aplica_al_confirmar_el_codigo(
        self,
        usuario,
        tipo,
        valor_solicitado,
        valor_normalizado,
        campo,
    ):
        solicitud = solicitar_cambio(usuario, tipo, valor_solicitado)
        confirmacion = confirmar_cambio(
            usuario, tipo, valor_solicitado, ultimo_codigo(usuario)
        )

        assert solicitud.status_code == 200
        assert confirmacion.status_code == 200
        assert confirmacion.data == {
            "mensaje": "Contacto actualizado correctamente.",
            "tipo": tipo,
        }
        usuario.refresh_from_db()
        assert getattr(usuario, campo) == valor_normalizado
        assert getattr(usuario, f"{campo}_verificado") is True

        correo, telefono = contacto_en_perfil(usuario)
        assert (correo if tipo == "correo" else telefono) == valor_normalizado


@pytest.mark.django_db
class TestDatoDuplicado:
    @pytest.mark.parametrize(
        ("tipo", "valor_duplicado"),
        [
            # Mismo correo con otras mayúsculas y mismo teléfono sin formato E.164:
            # la comparación se hace después de normalizar.
            ("correo", "OCUPADO@Ejemplo.com"),
            ("telefono", "443 111 2233"),
        ],
    )
    def test_solicitud_con_dato_de_otra_cuenta_se_rechaza_sin_enviar_codigo(
        self,
        usuario,
        tipo,
        valor_duplicado,
    ):
        UsuarioFactory(email="ocupado@ejemplo.com", telefono="+524431112233")

        respuesta = solicitar_cambio(usuario, tipo, valor_duplicado)

        assert respuesta.status_code == 400
        assert respuesta.data["campos"]["valor"] == [MENSAJE_DUPLICADO]
        assert not CodigoVerificacion.objects.filter(
            usuario=usuario, proposito=Proposito.CAMBIO_CONTACTO
        ).exists()
        assert not Notificacion.objects.filter(destinatario=usuario).exists()
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)

    @pytest.mark.parametrize(
        ("tipo", "valor_solicitado", "valor_normalizado", "campo"),
        CAMBIOS_VALIDOS,
    )
    def test_dato_ocupado_entre_solicitud_y_confirmacion_se_rechaza(
        self,
        usuario,
        tipo,
        valor_solicitado,
        valor_normalizado,
        campo,
    ):
        assert solicitar_cambio(usuario, tipo, valor_solicitado).status_code == 200
        codigo = ultimo_codigo(usuario)
        UsuarioFactory(**{campo: valor_normalizado})

        respuesta = confirmar_cambio(usuario, tipo, valor_solicitado, codigo)

        assert respuesta.status_code == 400
        assert respuesta.data["campos"]["valor"] == [MENSAJE_DUPLICADO]
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)


@pytest.mark.django_db
class TestContactoNoCambiaSinCodigo:
    @pytest.mark.parametrize(
        ("tipo", "valor_solicitado", "valor_normalizado", "campo"),
        CAMBIOS_VALIDOS,
    )
    def test_solicitar_no_cambia_el_contacto_hasta_confirmar(
        self,
        usuario,
        tipo,
        valor_solicitado,
        valor_normalizado,
        campo,
    ):
        respuesta = solicitar_cambio(usuario, tipo, valor_solicitado)

        assert respuesta.status_code == 200
        assert respuesta.data == {"mensaje": "Enviamos un código al contacto nuevo."}
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)

    @pytest.mark.parametrize(
        ("tipo", "valor_solicitado", "valor_normalizado", "campo"),
        CAMBIOS_VALIDOS,
    )
    def test_codigo_incorrecto_no_cambia_el_contacto(
        self,
        usuario,
        tipo,
        valor_solicitado,
        valor_normalizado,
        campo,
    ):
        solicitar_cambio(usuario, tipo, valor_solicitado)
        codigo_correcto = ultimo_codigo(usuario)
        codigo_incorrecto = "000000" if codigo_correcto != "000000" else "111111"

        respuesta = confirmar_cambio(usuario, tipo, valor_solicitado, codigo_incorrecto)

        assert respuesta.status_code == 400
        assert respuesta.data["campos"]["codigo"] == ["El código es incorrecto."]
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)

    def test_codigo_de_otro_contacto_no_sirve(self, usuario):
        solicitar_cambio(usuario, "correo", "solicitado@ejemplo.com")
        codigo = ultimo_codigo(usuario)

        respuesta = confirmar_cambio(usuario, "correo", "distinto@ejemplo.com", codigo)

        assert respuesta.status_code == 400
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)

    @pytest.mark.parametrize(
        ("campo", "valor"),
        [
            ("correo", "directo@ejemplo.com"),
            ("email", "directo@ejemplo.com"),
            ("telefono", "+524431112233"),
        ],
    )
    def test_patch_del_perfil_no_permite_saltarse_el_codigo(self, usuario, campo, valor):
        respuesta = api_de(usuario).patch(PERFIL, {campo: valor}, format="json")

        assert respuesta.status_code == 400
        assert respuesta.data["campos"][campo] == [
            "Este campo no se puede modificar desde el perfil."
        ]
        assert contacto_en_perfil(usuario) == (CORREO_ACTUAL, TELEFONO_ACTUAL)
