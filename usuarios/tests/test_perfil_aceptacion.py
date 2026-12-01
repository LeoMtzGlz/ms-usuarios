"""HU-21 / ST-165: pruebas de aceptación de edición del contacto propio."""

import pytest
from django.core.cache import cache
from django.core.management import call_command

from notificaciones.models import Notificacion
from usuarios.tests.factories import PASSWORD_PRUEBA, UsuarioFactory
from usuarios.tests.helpers_admin import api_de


SOLICITAR = "/api/v1/auth/perfil/contacto/solicitar/"
CONFIRMAR = "/api/v1/auth/perfil/contacto/confirmar/"


@pytest.fixture(autouse=True)
def limpiar_limite_de_solicitudes(db):
    """Aísla el límite por cuenta usado por el endpoint de solicitud."""
    call_command("createcachetable", verbosity=0)
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def usuario(db, llaves):
    return UsuarioFactory(
        email="actual@ejemplo.com",
        telefono="+524431234567",
        email_verificado=True,
        telefono_verificado=True,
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


@pytest.mark.django_db
class TestAceptacionCambioContacto:
    @pytest.mark.parametrize(
        ("tipo", "valor_solicitado", "valor_normalizado", "campo"),
        [
            ("correo", "Nuevo@Ejemplo.com", "nuevo@ejemplo.com", "email"),
            ("telefono", "443 111 2233", "+524431112233", "telefono"),
        ],
    )
    def test_edicion_correcta_se_aplica_despues_de_confirmar_codigo(
        self,
        usuario,
        tipo,
        valor_solicitado,
        valor_normalizado,
        campo,
    ):
        solicitud = solicitar_cambio(usuario, tipo, valor_solicitado)
        codigo = ultimo_codigo(usuario)
        confirmacion = confirmar_cambio(usuario, tipo, valor_solicitado, codigo)

        assert solicitud.status_code == 200
        assert confirmacion.status_code == 200
        usuario.refresh_from_db()
        assert getattr(usuario, campo) == valor_normalizado
        assert confirmacion.data == {
            "mensaje": "Contacto actualizado correctamente.",
            "tipo": tipo,
        }

    @pytest.mark.parametrize(
        ("tipo", "valor_duplicado"),
        [
            ("correo", "ocupado@ejemplo.com"),
            ("telefono", "+524431112233"),
        ],
    )
    def test_dato_duplicado_se_rechaza_sin_modificar_la_cuenta(
        self,
        usuario,
        tipo,
        valor_duplicado,
    ):
        UsuarioFactory(
            email="ocupado@ejemplo.com",
            telefono="+524431112233",
        )
        contacto_anterior = (usuario.email, usuario.telefono)

        respuesta = solicitar_cambio(usuario, tipo, valor_duplicado)

        assert respuesta.status_code == 400
        assert respuesta.data["campos"]["valor"] == [
            "Este dato ya está registrado en otra cuenta."
        ]
        usuario.refresh_from_db()
        assert (usuario.email, usuario.telefono) == contacto_anterior

    @pytest.mark.parametrize(
        ("tipo", "valor_nuevo"),
        [
            ("correo", "pendiente@ejemplo.com"),
            ("telefono", "443 111 2233"),
        ],
    )
    def test_contacto_no_cambia_mientras_el_codigo_no_se_confirme(
        self,
        usuario,
        tipo,
        valor_nuevo,
    ):
        contacto_anterior = (usuario.email, usuario.telefono)

        respuesta = solicitar_cambio(usuario, tipo, valor_nuevo)

        assert respuesta.status_code == 200
        usuario.refresh_from_db()
        assert (usuario.email, usuario.telefono) == contacto_anterior

