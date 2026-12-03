import json
import pytest
import respx
import httpx
from django.test import override_settings
from usuarios.models import Usuario, Estado
from usuarios.vinculacion import vincular_entidad
from comun.errores import EntidadNoEncontrada, EntidadYaVinculada, ServicioExternoNoDisponible
from rest_framework.exceptions import ValidationError

# t-38/st-239: Pruebas con el servicio externo simulado (respx)
# Se simulan las respuestas del servicio externo para probar la vinculación.


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular", VINCULACION_TOKEN="test-token")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_exitosa():
    """Prueba 1: El servicio externo responde 200 OK y la vinculación es exitosa."""
    route = respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(200, json={"mensaje": "Vinculado correctamente"})
    )
    
    usuario = Usuario.objects.create_user(
        email="vinculacion_exitosa@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    entidad_id = "123e4567-e89b-12d3-a456-426614174000"
    tipo_entidad = "conductor"
    
    vincular_entidad(usuario, tipo_entidad=tipo_entidad, entidad_id=entidad_id)
    
    assert route.called
    assert route.call_count == 1
    request = route.calls.last.request
    assert request.method == "POST"
    assert str(request.url) == "https://servicio-externo.test/vincular"
    assert request.headers["Authorization"] == "Bearer test-token"
    
    # t-38/st-239: Corrección de Sergio - Usar json.loads en lugar de eval
    body = json.loads(request.content.decode("utf-8"))
    assert body["user_id"] == str(usuario.id)
    assert body["entidad"]["tipo"] == tipo_entidad
    assert body["entidad"]["id"] == entidad_id


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_ficha_inexistente():
    """Prueba 2: El servicio externo responde 404 y se lanza EntidadNoEncontrada."""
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
    assert route.call_count == 1


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_ficha_ya_vinculada():
    """Prueba 3: El servicio externo responde 409 y se lanza EntidadYaVinculada."""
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
    assert route.call_count == 1


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_error_de_conexion():
    """Prueba 4: Error de conexión lanza ServicioExternoNoDisponible."""
    respx.post("https://servicio-externo.test/vincular").mock(
        side_effect=httpx.ConnectError("Connection failed")
    )
    
    usuario = Usuario.objects.create_user(
        email="error_conexion@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(ServicioExternoNoDisponible):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_timeout():
    """Prueba 5: Timeout lanza ServicioExternoNoDisponible."""
    respx.post("https://servicio-externo.test/vincular").mock(
        side_effect=httpx.TimeoutException("Timeout")
    )
    
    usuario = Usuario.objects.create_user(
        email="timeout@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(ServicioExternoNoDisponible):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_error_500():
    """Prueba 6: Error HTTP 500 lanza ServicioExternoNoDisponible."""
    respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(500, json={"error": "Internal Server Error"})
    )
    
    usuario = Usuario.objects.create_user(
        email="error_500@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(ServicioExternoNoDisponible):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")


@override_settings(VINCULACION_URL="")
@pytest.mark.django_db
def test_vinculacion_url_no_configurada():
    """Prueba 7: URL no configurada lanza ServicioExternoNoDisponible."""
    usuario = Usuario.objects.create_user(
        email="url_vacia@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    with pytest.raises(ServicioExternoNoDisponible):
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")


@override_settings(VINCULACION_URL="https://servicio-externo.test/vincular")
@pytest.mark.django_db
@respx.mock
def test_vinculacion_error_400():
    """Prueba 8: Error HTTP 400 lanza ValidationError con el mensaje esperado."""
    respx.post("https://servicio-externo.test/vincular").mock(
        return_value=httpx.Response(400, json={"error": "Datos inválidos"})
    )
    
    usuario = Usuario.objects.create_user(
        email="error_400@example.com", password="Password123!",
        first_name="Test", last_name="User", estado=Estado.ACTIVO
    )
    
    # t-38/st-239: Corrección de Sergio - Validar el contenido del error 400
    with pytest.raises(ValidationError) as exc_info:
        vincular_entidad(usuario, tipo_entidad="conductor", entidad_id="00000000-0000-0000-0000-000000000000")
    
    assert "vinculacion" in exc_info.value.detail
    assert "El servicio externo rechazó los datos de la entidad." in exc_info.value.detail["vinculacion"]