from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.cache import patch_cache_control

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

# --- Imports para el Login (ST-82) ---
from comun.eventos import registrar_evento
from usuarios.codigos import generar_codigo
from usuarios.llaves import jwks_desde_pem
from usuarios.models import Canal, Estado, Proposito, Usuario
from usuarios.serializers import (
    ActivarSerializer,
    CambiarPasswordSerializer,
    RegistroSerializer,
)
from usuarios.tokens import (
    CustomTokenObtainPairSerializer,
    CustomTokenRefreshSerializer,
    LogoutSerializer,
)

class RegistroRespuestaSerializer(RegistroSerializer):
    """Solo documenta el 201 (OpenAPI); la vista arma el cuerpo a mano."""

    canal_codigo = serializers.ChoiceField(
        choices=Canal.choices,
        help_text="Canal por el que salió el código",
    )
    canal_sustituido = serializers.BooleanField(
        help_text="true si no es el canal preferido",
    )

class RegistroView(APIView):
    """HU-02 / ST-66: POST /api/v1/auth/registro/

    Crea la cuenta (pendiente, rol cliente) y encola el código de activación.
    Todo ocurre en una sola transacción: si falla el código o la notificación,
    la cuenta tampoco se crea. Responde 201 sin tokens: la sesión se inicia
    hasta que la cuenta se active (HU-03).

    HU-01 / ST-61: además de los datos de la cuenta, informa canal_codigo
    (por dónde salió el código) y canal_sustituido (true si no es el canal
    preferido, p. ej. WhatsApp sin teléfono sale por correo).
    """

    # t-24/st-179: Limitar el registro a 5 solicitudes por hora por IP
    throttle_scope = "registro"

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        request=RegistroSerializer,
        responses={201: RegistroRespuestaSerializer},
        tags=["auth"],
    )
    def post(self, request):
        serializer = RegistroSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            usuario = serializer.save()
            registro = generar_codigo(usuario, Proposito.ACTIVACION)

        registrar_evento("registro", usuario, request, canal=usuario.canal_preferido)

        # No replicar este aviso en la recuperación de contraseña (HU-10):
        # revelaría si la cuenta existe.
        cuerpo = {
            **serializer.data,
            "canal_codigo": str(registro.canal),
            "canal_sustituido": (
                str(registro.canal) != str(usuario.canal_preferido)
            ),
        }

        return Response(cuerpo, status=status.HTTP_201_CREATED)

class ActivarCuentaView(APIView):
    """HU-03 / ST-72: POST /api/v1/auth/activar/"""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=ActivarSerializer, responses={200: ActivarSerializer}, tags=["auth"])
    def post(self, request):
        serializer = ActivarSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        usuario = serializer.validated_data["usuario"]
        registro = serializer.validated_data["registro_codigo"]

        usuario.estado = Estado.ACTIVO
        if registro.canal == Canal.CORREO:
            usuario.email_verificado = True
        elif registro.canal == Canal.WHATSAPP:
            usuario.telefono_verificado = True
        usuario.save(update_fields=["estado", "email_verificado", "telefono_verificado"])

        return Response(
            {
                "id": str(usuario.id),
                "correo": usuario.email,
                "estado": usuario.estado,
                "mensaje": "Cuenta activada.",
            },
            status=status.HTTP_200_OK,
        )

class CustomTokenObtainPairView(TokenObtainPairView):
    """HU-05 / ST-82: POST /api/v1/auth/login/"""

    permission_classes = [AllowAny]
    # t-24/st-179: Limitar el login a 10 solicitudes por minuto por IP
    throttle_scope = "login"

    serializer_class = CustomTokenObtainPairSerializer

# t-07/st-90: Renovación de tokens con validación del usuario y sus claims
class CustomTokenRefreshView(TokenRefreshView):
    """HU-07 / ST-90: Renovar access y refresh tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = CustomTokenRefreshSerializer

# t-08/st-94: Cierre de sesión mediante revocación del refresh token.
class LogoutView(APIView):
    """HU-08 / ST-94: POST /api/v1/auth/logout/

    Requiere un access válido y revoca el refresh del mismo usuario.
    Solo exige IsAuthenticated: debe funcionar también con contraseña temporal.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=LogoutSerializer,
        responses={
            200: OpenApiResponse(description="Sesión cerrada (también si ya estaba cerrada)"),
            400: OpenApiResponse(description="Falta el refresh token"),
            401: OpenApiResponse(description="Sin access válido, o refresh inválido o vencido"),
            403: OpenApiResponse(description="El refresh pertenece a otro usuario"),
        },
        tags=["auth"],
        summary="Cerrar sesión e invalidar el refresh token",
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        registrar_evento("logout", request.user, request)

        return Response(
            {"mensaje": "Sesión cerrada correctamente."},
            status=status.HTTP_200_OK,
        )
    
# t-14/st-135
class LlavePublicaClaveSerializer(serializers.Serializer):
    kty = serializers.CharField()
    use = serializers.CharField()
    alg = serializers.CharField()
    kid = serializers.CharField()
    n = serializers.CharField()
    e = serializers.CharField()


class LlavePublicaRespuestaSerializer(serializers.Serializer):
    keys = LlavePublicaClaveSerializer(many=True)


class LlavePublicaErrorSerializer(serializers.Serializer):
    codigo = serializers.CharField()
    mensaje = serializers.CharField()
    campos = serializers.DictField()


class LlavePublicaView(APIView):
    """T-14/ST-135: publica la llave de verificación RS256 como JWKS."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["auth"],
        summary="Descargar la llave pública de verificación",
        responses={
            200: LlavePublicaRespuestaSerializer,
            503: LlavePublicaErrorSerializer,
        },
    )
    def get(self, request):
        try:
            contenido = jwks_desde_pem(settings.SIMPLE_JWT["VERIFYING_KEY"])
        except (KeyError, TypeError, ValueError):
            return Response(
                {
                    "codigo": "llave_publica_no_configurada",
                    "mensaje": "La llave pública no está disponible.",
                    "campos": {},
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        respuesta = Response(contenido)
        patch_cache_control(respuesta, public=True, max_age=60 * 60)
        return respuesta

# ==========================================
# Vistas para HU-29 (Aviso de Privacidad) - t-29/st-201
# ==========================================

class PrivacidadInfoView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["Privacidad"],
        summary="Obtener la versión vigente del aviso de privacidad",
        responses={
            200: OpenApiResponse(
                description="Versión y URL del aviso"
            )
        },
    )
    def get(self, request):
        return Response({
            "version": settings.VERSION_AVISO_PRIVACIDAD,
            "url": settings.URL_AVISO_PRIVACIDAD,
        })

class AceptarPrivacidadView(APIView):
    @extend_schema(
        tags=["Privacidad"],
        summary="Aceptar el aviso de privacidad",
        responses={
            200: OpenApiResponse(
                description="Aviso aceptado correctamente"
            )
        },
    )
    def post(self, request):
        user = request.user
        user.version_privacidad = settings.VERSION_AVISO_PRIVACIDAD
        user.acepto_privacidad_en = timezone.now()
        user.save(
            update_fields=[
                "version_privacidad",
                "acepto_privacidad_en",
            ]
        )

        # t-29/st-201: Registro en la bitácora
        registrar_evento(
            "privacidad_aceptada",
            user,
            request,
            version=user.version_privacidad,
        )

        return Response({
            "mensaje": "Aviso de privacidad aceptado correctamente.",
            "version": user.version_privacidad,
        })


# ==========================================
# HU-11 / ST-112: Cambiar mi contraseña
# ==========================================

class CambiarPasswordView(APIView):
    """POST /api/v1/auth/cambiar-password/

    Usuario autenticado envía contraseña actual + nueva + confirmación.
    Valida con los validadores de Django, aplica Usuario.cambiar_password()
    (marca definitiva, incrementa token_version y registra el evento).

    Solo exige IsAuthenticated: debe funcionar también con contraseña temporal
    (ContrasenaDefinitiva no aplica aquí; ver ST-116).

    La emisión de tokens nuevos corresponde a ST-113.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=CambiarPasswordSerializer,
        responses={
            200: OpenApiResponse(
                description="Contraseña actualizada; se devuelven access y refresh nuevos"
            ),
            400: OpenApiResponse(
                description="Datos inválidos o contraseña actual incorrecta"
            ),
            401: OpenApiResponse(
                description="No autenticado"
            ),
        },
        tags=["auth"],
        summary="Cambiar la contraseña del usuario autenticado",
    )
    def post(self, request):
        tenia_mfa = bool(request.auth and request.auth.get("mfa") is True)
        serializer = CambiarPasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        usuario = serializer.save()

        # ST-113: tokens nuevos con claims actualizados
        # (token_version y debe_cambiar_password)
        refresh = CustomTokenObtainPairSerializer.get_token(usuario)
        # ST-214: cambiar la contraseña no invalida el segundo factor que ya se
        # completó en esta sesión. Los tokens nuevos conservan ese nivel de acceso.
        if tenia_mfa:
            refresh["mfa"] = True

        return Response(
            {
                "mensaje": "Contraseña actualizada correctamente.",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_200_OK,
        )

class LogoutTodoView(APIView):
    """HU-09 / ST-98: POST /api/v1/auth/logout-todo/

    Cierra sesión en todos los dispositivos: incrementa token_version
    y ningún dispositivo puede renovar después (ST-90 compara token_version).
    Nota: un access ya emitido sigue sirviendo hasta 15 minutos porque
    JWTAuthentication no revisa token_version. Solo el refresh queda inválido.
    """

    
    @extend_schema(
        tags=["auth"],
        summary="Cerrar sesión en todos los dispositivos",
        responses={
            200: OpenApiResponse(description="Sesión cerrada en todos los dispositivos"),
            401: OpenApiResponse(description="No autenticado"),
        },
    )
    def post(self, request):
        usuario = request.user
        Usuario.objects.filter(pk=usuario.pk).update(token_version=F("token_version") + 1)

        registrar_evento("logout_todo", usuario, request)

        return Response(
            {"mensaje": "Sesión cerrada en todos los dispositivos."},
            status=status.HTTP_200_OK,
        )
