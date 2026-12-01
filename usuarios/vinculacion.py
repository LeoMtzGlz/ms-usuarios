"""Cliente del servicio externo de vinculación (ST-237, contrato en docs/HU-38/ST-238)."""
import logging

import httpx
from django.conf import settings
from rest_framework.exceptions import ValidationError

from comun.errores import EntidadNoEncontrada, EntidadYaVinculada, ServicioExternoNoDisponible

logger = logging.getLogger("svc.vinculacion")


def vincular_entidad(usuario, tipo_entidad, entidad_id):
    """Vincula `usuario` con la entidad externa. Solo lanza errores del catálogo; nunca loguea
    el token ni el cuerpo de la respuesta."""
    if not settings.VINCULACION_URL:
        logger.warning("VINCULACION_URL no está configurada")
        raise ServicioExternoNoDisponible()
    token = settings.VINCULACION_TOKEN
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        resp = httpx.post(
            settings.VINCULACION_URL,
            json={"user_id": str(usuario.id), "entidad": {"tipo": tipo_entidad, "id": str(entidad_id)}},
            headers=headers,
            timeout=settings.VINCULACION_TIMEOUT,
        )
    except (httpx.HTTPError, httpx.InvalidURL) as exc:  # InvalidURL no hereda de HTTPError
        logger.warning("Servicio de vinculación inalcanzable: %s", type(exc).__name__)
        raise ServicioExternoNoDisponible() from None
    estatus = resp.status_code
    if 200 <= estatus < 300:
        return
    logger.warning("Servicio de vinculación respondió %s", estatus)  # solo el estatus
    if estatus == 404:
        raise EntidadNoEncontrada()
    if estatus == 409:
        raise EntidadYaVinculada()
    if estatus == 400:
        raise ValidationError({"vinculacion": ["El servicio externo rechazó los datos de la entidad."]})
    raise ServicioExternoNoDisponible()
