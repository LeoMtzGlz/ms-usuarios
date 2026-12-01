import pytest
import respx
import httpx
#from django.urls import reverse
from django.conf import settings
from usuarios.models import Usuario, Estado
from usuarios.vinculacion import vincular_entidad
from comun.errores import EntidadNoEncontrada, EntidadYaVinculada

# t-38/st-239: Pruebas con el servicio externo simulado usando respx.
# Se simulan las respuestas del servicio externo para probar la vinculación.

@pytest.mark.django_db
@respx.mock
def test_vinculacion_exitosa():
    """Prueba 1: El servicio externo responde 200 OK y la vinculación es exitosa."""
    settings.VINCULACION_URL = "https://servicio-externo.test/vincular"
    
    # Simulamos que el servicio externo responde 200 OK
    route = respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(200, json={"mensaje": "Vinculado correctamente"})
    )
    
    usuario = Usuario.objects.create_user(
        email="vinculacion_exitosa@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    # Llamamos a la función de vinculación
    vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="123e4567-e89b-12d3-a456-426614174000")
    
    # Verificamos que se haya llamado al servicio externo
    assert route.called
    assert route.calls.last.request.url == "https://servicio-externo.test/vincular"


@pytest.mark.django_db
@respx.mock
def test_vinculacion_ficha_inexistente():
    """Prueba 2: El servicio externo responde 404 y se lanza EntidadNoEncontrada."""
    settings.VINCULACION_URL = "https://servicio-externo.test/vincular"
    
    route = respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(404, json={"error": "Ficha no encontrada"})
    )
    
    usuario = Usuario.objects.create_user(
        email="ficha_inexistente@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(EntidadNoEncontrada):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")
    
    assert route.called


@pytest.mark.django_db
@respx.mock
def test_vinculacion_ficha_ya_vinculada():
    """Prueba 3: El servicio externo responde 409 y se lanza EntidadYaVinculada."""
    settings.VINCULACION_URL = "https://servicio-externo.test/vincular"
    
    route = respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(409, json={"error": "Ficha ya vinculada"})
    )
    
    usuario = Usuario.objects.create_user(
        email="ficha_ya_vinculada@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(EntidadYaVinculada):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="123e4567-e89b-12d3-a456-426614174111")
    
    assert route.called