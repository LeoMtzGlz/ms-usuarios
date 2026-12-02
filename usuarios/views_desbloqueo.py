"""t-20/st-159: POST /api/v1/usuarios/{id}/desbloquear/ · solo administradores (HU-20).

Desbloquea una cuenta bloqueada por intentos fallidos de inicio de sesión (django-axes, HU-25)
para que el usuario no espere los 15 minutos si el administrador ya confirmó que es él.

- Usa axes reset para ese usuario: borra sus AccessAttempt y con eso reinicia los intentos.
- Busca los intentos igual que usuarios/bloqueos.py decide si la cuenta está bloqueada (HU-16):
  por el correo sin importar mayúsculas o por el teléfono. Así, después de desbloquear, el listado
  ya no la muestra como bloqueada, aunque Axes haya guardado el correo con otras mayúsculas.
- Solo toca los intentos de esa cuenta; los de otras cuentas no cambian.
- Si la cuenta no estaba bloqueada responde igual, con intentos_reiniciados = 0.
- `bloqueada` en la respuesta se calcula con usuarios/bloqueos.py después del reset, no se supone.
- Queda en la bitácora con el mismo criterio que password_restablecido (st-156): el evento es
  del administrador y lleva el id de la cuenta desbloqueada.
"""

from axes.models import AccessAttempt
from axes.utils import reset
from django.db.models import Q
from django.db.models.functions import Lower
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from comun.eventos import registrar_evento
from comun.permisos import EsAdministrador, permisos_por_defecto_mas
from usuarios.bloqueos import con_bloqueada
from usuarios.models import Usuario

RespuestaDesbloqueo = inline_serializer(
    name="DesbloquearUsuarioRespuesta",
    fields={
        "id": serializers.UUIDField(),
        "bloqueada": serializers.BooleanField(),
        "intentos_reiniciados": serializers.IntegerField(
            help_text="Registros de intentos fallidos que se borraron (0 si no estaba bloqueada)."
        ),
    },
)


def identificadores_axes(usuario):
    """Los `username` con los que Axes guardó intentos de esta cuenta (mismo criterio que bloqueos.py)."""
    de_la_cuenta = Q(identificador=usuario.email.lower())
    if usuario.telefono:  # sin teléfono no se compara: username=None buscaría intentos sin usuario
        de_la_cuenta |= Q(username=usuario.telefono)
    intentos = AccessAttempt.objects.annotate(identificador=Lower("username")).filter(de_la_cuenta)
    return sorted(set(intentos.values_list("username", flat=True)))


def desbloquear(usuario):
    """Reinicia los intentos fallidos de la cuenta con axes reset y devuelve cuántos se borraron."""
    return sum(reset(username=identificador) for identificador in identificadores_axes(usuario))


class DesbloquearUsuarioView(GenericAPIView):
    """POST /api/v1/usuarios/{id}/desbloquear/ · solo administradores."""

    permission_classes = permisos_por_defecto_mas(EsAdministrador)
    queryset = Usuario.objects.all()

    @extend_schema(
        summary="Desbloquear una cuenta bloqueada por intentos fallidos (solo admin)",
        request=None,
        responses={
            200: RespuestaDesbloqueo,
            401: OpenApiResponse(description="Sin token"),
            403: OpenApiResponse(description="No es administrador"),
            404: OpenApiResponse(description="Usuario no existe"),
        },
        tags=["usuarios"],
    )
    def post(self, request, *args, **kwargs):
        usuario = self.get_object()
        reiniciados = desbloquear(usuario)
        bloqueada = con_bloqueada(Usuario.objects.filter(pk=usuario.pk)).values_list("bloqueada", flat=True).get()

        registrar_evento(
            "usuario_desbloqueado",
            request.user,
            request,
            desbloqueado_id=str(usuario.pk),
            intentos_reiniciados=reiniciados,
        )

        return Response({"id": str(usuario.pk), "bloqueada": bloqueada, "intentos_reiniciados": reiniciados})
